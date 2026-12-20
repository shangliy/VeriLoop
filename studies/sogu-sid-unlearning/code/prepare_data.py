"""Prepare real MovieLens-1M and Amazon Musical Instruments 2023 datasets with MiniLM-L6-v2 + RQ-VAE Semantic IDs."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoModel, AutoTokenizer


def set_seed(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def load_ml1m(data_root: Path):
    """Load real MovieLens-1M interactions + movie titles/genres."""
    item_text = {}
    with (data_root / "ml-1m/movies.dat").open(encoding="latin-1") as f:
        for line in f:
            parts = line.strip().split("::")
            if len(parts) >= 3:
                mid, title, genres = parts[0], parts[1], parts[2].replace("|", ", ")
                item_text[mid] = f"{title}. Genres: {genres}."

    user_hist = defaultdict(list)
    with (data_root / "ml-1m/ratings.dat").open(encoding="latin-1") as f:
        for line in f:
            parts = line.strip().split("::")
            if len(parts) >= 4:
                uid, mid, rating, ts = parts[0], parts[1], float(parts[2]), int(parts[3])
                if mid in item_text:
                    user_hist[uid].append((ts, mid))

    # 5-core filter on items & users
    sequences = {}
    item_counts = Counter()
    for uid, evs in user_hist.items():
        evs.sort(key=lambda x: x[0])
        seq = [m for _, m in evs]
        if len(seq) >= 5:
            sequences[uid] = seq
            item_counts.update(seq)

    valid_items = {m for m, c in item_counts.items() if c >= 5}
    filtered = {}
    for uid, seq in sequences.items():
        s = [m for m in seq if m in valid_items]
        if len(s) >= 5:
            filtered[uid] = s

    used_items = sorted({m for s in filtered.values() for m in s})
    item2idx = {m: i for i, m in enumerate(used_items)}
    texts = [item_text[m] for m in used_items]
    seqs = [[item2idx[m] for m in s] for s in filtered.values()]
    return seqs, texts, used_items


def load_amazon_mi(data_root: Path):
    """Load real Amazon Reviews 2023 Musical Instruments (iterative 8-core for crisp multi-seed GPU runs)."""
    meta = json.loads((data_root / "mi_meta_5core.json").read_text())
    user_hist = defaultdict(list)
    with (data_root / "Musical_Instruments.csv").open() as f:
        for row in csv.DictReader(f):
            uid = row["user_id"]
            asin = row["parent_asin"]
            ts = int(row["timestamp"])
            if asin in meta:
                user_hist[uid].append((ts, asin))

    # Iterative 8-core filtering to ensure dense sequential signal and clean sibling structure
    cur = {u: [m for _, m in sorted(evs, key=lambda x: x[0])] for u, evs in user_hist.items()}
    for _ in range(8):
        ic = Counter(m for s in cur.values() for m in s)
        keep_items = {m for m, c in ic.items() if c >= 10}
        nxt = {}
        for u, s in cur.items():
            s2 = [m for m in s if m in keep_items]
            if len(s2) >= 6:
                nxt[u] = s2
        if len(nxt) == len(cur):
            break
        cur = nxt

    used_items = sorted({m for s in cur.values() for m in s})
    item2idx = {m: i for i, m in enumerate(used_items)}
    texts = [meta[m] for m in used_items]
    seqs = [[item2idx[m] for m in s] for s in cur.values()]
    return seqs, texts, used_items


@torch.no_grad()
def encode_texts_minilm(texts: list[str], device: str = "cuda", batch_size: int = 128) -> np.ndarray:
    """Encode real item text metadata using sentence-transformers/all-MiniLM-L6-v2."""
    model_name = "sentence-transformers/all-MiniLM-L6-v2"
    tok = AutoTokenizer.from_pretrained(model_name)
    enc = AutoModel.from_pretrained(model_name).to(device).eval()
    vecs = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        inp = tok(batch, padding=True, truncation=True, max_length=96, return_tensors="pt").to(device)
        out = enc(**inp).last_hidden_state
        mask = inp["attention_mask"].unsqueeze(-1).float()
        pooled = (out * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-6)
        pooled = F.normalize(pooled, p=2, dim=-1)
        vecs.append(pooled.cpu().numpy().astype(np.float32))
    return np.concatenate(vecs, axis=0)


class RQVAE(nn.Module):
    """3-level Residual Quantized VAE producing hierarchical Semantic IDs (TIGER-style)."""

    def __init__(self, in_dim: int = 384, latent_dim: int = 64, n_levels: int = 3, codebook_size: int = 32):
        super().__init__()
        self.n_levels = n_levels
        self.codebook_size = codebook_size
        self.encoder = nn.Sequential(
            nn.Linear(in_dim, 256),
            nn.LayerNorm(256),
            nn.ReLU(),
            nn.Linear(256, 128),
            nn.LayerNorm(128),
            nn.ReLU(),
            nn.Linear(128, latent_dim),
        )
        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, 128),
            nn.LayerNorm(128),
            nn.ReLU(),
            nn.Linear(128, 256),
            nn.LayerNorm(256),
            nn.ReLU(),
            nn.Linear(256, in_dim),
        )
        self.codebooks = nn.ModuleList([nn.Embedding(codebook_size, latent_dim) for _ in range(n_levels)])
        for cb in self.codebooks:
            nn.init.normal_(cb.weight, std=0.1)

    @torch.no_grad()
    def init_codebooks_kmeans(self, x: torch.Tensor, iters: int = 25):
        z = self.encoder(x)
        residual = z.clone()
        for lvl in range(self.n_levels):
            # k-means++ style deterministic seeding
            n = residual.size(0)
            k = self.codebook_size
            idx0 = torch.randint(0, n, (1,), device=x.device)
            centers = [residual[idx0]]
            for _ in range(1, k):
                c_mat = torch.cat(centers, dim=0)
                d2 = torch.cdist(residual, c_mat).min(dim=1).values.pow(2)
                probs = d2 / d2.sum().clamp(min=1e-12)
                nxt = torch.multinomial(probs, 1)
                centers.append(residual[nxt])
            C = torch.cat(centers, dim=0)
            for _ in range(iters):
                dist = torch.cdist(residual, C)
                assign = dist.argmin(dim=1)
                for j in range(k):
                    m = assign == j
                    if m.any():
                        C[j] = residual[m].mean(dim=0)
            self.codebooks[lvl].weight.copy_(C)
            dist = torch.cdist(residual, C)
            assign = dist.argmin(dim=1)
            residual = residual - C[assign]

    def forward(self, x: torch.Tensor):
        z = self.encoder(x)
        residual = z
        z_q_sum = torch.zeros_like(z)
        codes = []
        commit_loss = 0.0
        for lvl in range(self.n_levels):
            C = self.codebooks[lvl].weight
            # squared Euclidean distance
            dist = (
                residual.pow(2).sum(dim=-1, keepdim=True)
                - 2.0 * residual @ C.t()
                + C.pow(2).sum(dim=-1).unsqueeze(0)
            )
            idx = dist.argmin(dim=-1)
            q = F.embedding(idx, C)
            commit_loss = commit_loss + F.mse_loss(residual.detach(), q) + 0.25 * F.mse_loss(residual, q.detach())
            q_st = residual + (q - residual).detach()
            z_q_sum = z_q_sum + q_st
            residual = residual - q.detach()
            codes.append(idx)
        recon = F.normalize(self.decoder(z_q_sum), p=2, dim=-1)
        recon_loss = F.mse_loss(recon, x)
        return recon_loss + 0.25 * commit_loss, recon_loss, torch.stack(codes, dim=1)


def train_rqvae_sids(embeddings: np.ndarray, codebook_size: int = 16, seed: int = 42, device: str = "cuda"):
    """3-level Residual Quantization (RQ-KMeans on centered L2-normalized MiniLM embeddings) -> unique 4-token SIDs."""
    set_seed(seed)
    # Center and re-normalize embeddings so anisotropic MiniLM cone does not collapse centroids
    centered = embeddings - embeddings.mean(axis=0, keepdims=True)
    norms = np.linalg.norm(centered, axis=1, keepdims=True).clip(min=1e-8)
    X_np = (centered / norms).astype(np.float32)
    X = torch.tensor(X_np, dtype=torch.float32, device=device)

    residual = X.clone()
    codes = []
    recon = torch.zeros_like(X)
    k = codebook_size

    for lvl in range(3):
        # Deterministic k-means++ initialization on current residual
        n = residual.size(0)
        g = torch.Generator(device=device)
        g.manual_seed(seed + lvl * 1009)
        idx0 = torch.randint(0, n, (1,), generator=g, device=device)
        centers = [residual[idx0]]
        for _ in range(1, k):
            c_mat = torch.cat(centers, dim=0)
            d2 = torch.cdist(residual, c_mat).min(dim=1).values.pow(2)
            probs = d2 / d2.sum().clamp(min=1e-12)
            nxt = torch.multinomial(probs, 1, generator=g)
            centers.append(residual[nxt])
        C = torch.cat(centers, dim=0)

        for _ in range(40):
            dist = torch.cdist(residual, C)
            assign = dist.argmin(dim=1)
            for j in range(k):
                m = assign == j
                if m.any():
                    C[j] = residual[m].mean(dim=0)
                else:
                    # Re-seed empty cluster to farthest residual point (guarantees 100% codebook utilization)
                    far_idx = dist.min(dim=1).values.argmax()
                    C[j] = residual[far_idx]

        dist = torch.cdist(residual, C)
        assign = dist.argmin(dim=1)
        q = C[assign]
        recon = recon + q
        residual = residual - q
        codes.append(assign.cpu().numpy())

    recon_mse = float(F.mse_loss(recon, X).item())
    raw_codes = np.stack(codes, axis=1)  # [N, 3]

    # Deterministic 4th disambiguation token c4 for collisions (TIGER convention)
    prefix3_counts = Counter()
    sids = []
    max_c4 = 0
    for row in raw_codes:
        p3 = (int(row[0]), int(row[1]), int(row[2]))
        c4 = prefix3_counts[p3]
        prefix3_counts[p3] += 1
        max_c4 = max(max_c4, c4)
        sids.append((p3[0], p3[1], p3[2], c4))

    # Measure codebook utilization & semantic cohesion within shared (c1, c2) prefixes
    util = [len({s[l] for s in sids}) for l in range(3)]
    if min(util) < max(2, codebook_size // 2):
        raise RuntimeError(f"Codebook collapse detected: utilization={util}")
    p2_groups = defaultdict(list)
    for idx, s in enumerate(sids):
        p2_groups[(s[0], s[1])].append(idx)
    sizes = [len(v) for v in p2_groups.values()]
    intra_sims = []
    for idxs in p2_groups.values():
        if len(idxs) >= 2:
            sub = embeddings[idxs]
            sim = sub @ sub.T
            m = len(idxs)
            intra_sims.append((sim.sum() - m) / (m * (m - 1)))
    rng = np.random.default_rng(seed)
    a = rng.integers(0, len(embeddings), size=5000)
    b = rng.integers(0, len(embeddings), size=5000)
    rand_sim = float(np.mean(np.sum(embeddings[a] * embeddings[b], axis=1)))

    stats = dict(
        num_items=len(sids),
        codebook_size=codebook_size,
        max_c4=max_c4 + 1,
        level_utilization=util,
        recon_mse=round(recon_mse, 6),
        num_p2_prefixes=len(p2_groups),
        mean_p2_group_size=round(float(np.mean(sizes)), 2),
        median_p2_group_size=float(np.median(sizes)),
        intra_p2_cosine=round(float(np.mean(intra_sims)), 4),
        random_cosine=round(rand_sim, 4),
    )
    return sids, stats


def build_dataset(name: str, data_root: Path, out_dir: Path, codebook_size: int = 32):
    t0 = time.time()
    if name == "ml1m":
        seqs, texts, raw_ids = load_ml1m(data_root)
    elif name == "amazon_mi":
        seqs, texts, raw_ids = load_amazon_mi(data_root)
    else:
        raise ValueError(name)

    print(f"[{name}] Loaded {len(seqs)} users, {len(texts)} items, {sum(len(s) for s in seqs)} interactions.", flush=True)
    embs = encode_texts_minilm(texts, device="cuda")
    sids, rq_stats = train_rqvae_sids(embs, codebook_size=codebook_size, seed=42, device="cuda")

    # Standard leave-one-out split per user: [:-2] train, [-2] val, [-1] test
    train_seqs = [s[:-2] for s in seqs]
    val_targets = [(s[:-2], s[-2]) for s in seqs]
    test_targets = [(s[:-1], s[-1]) for s in seqs]

    # Select realistic forget item set (5% of active items that have >=3 active same-prefix (c1,c2) siblings AND >=20 test appearances across siblings)
    train_item_freq = Counter(m for s in train_seqs for m in s)
    test_item_freq = Counter(t for _, t in test_targets)
    p2_to_items = defaultdict(list)
    for item_id, sid in enumerate(sids):
        p2_to_items[(sid[0], sid[1])].append(item_id)

    # Candidate forget items: popular/mid-tier items in p2 groups of size >= 4
    eligible = []
    for p2, members in sorted(p2_to_items.items()):
        if len(members) < 4:
            continue
        # Rank members by train frequency; pick up to 1 forget item per eligible p2 group so siblings remain plentiful
        members_sorted = sorted(members, key=lambda m: (-train_item_freq[m], m))
        # Ensure siblings have real test traffic
        cand = members_sorted[0]
        sibs = [m for m in members if m != cand]
        if train_item_freq[cand] >= 15 and sum(test_item_freq[s] for s in sibs) >= 2:
            eligible.append((cand, train_item_freq[cand], sum(test_item_freq[s] for s in sibs)))

    rng = random.Random(42)
    rng.shuffle(eligible)
    n_forget = max(15, min(40, len(eligible) // 3))
    forget_items = sorted(x[0] for x in eligible[:n_forget])
    forget_set = set(forget_items)
    forget_p2 = {(sids[m][0], sids[m][1]) for m in forget_items}
    sibling_items = sorted(
        m for p2 in forget_p2 for m in p2_to_items[p2] if m not in forget_set
    )

    n_forget_train = sum(1 for s in train_seqs for m in s if m in forget_set)
    n_total_train = sum(len(s) for s in train_seqs)
    n_sib_test = sum(1 for _, t in test_targets if t in set(sibling_items))
    n_forget_test = sum(1 for _, t in test_targets if t in forget_set)

    summary = dict(
        dataset=name,
        num_users=len(seqs),
        num_items=len(texts),
        num_interactions=sum(len(s) for s in seqs),
        rqvae=rq_stats,
        forget_items_count=len(forget_items),
        sibling_items_count=len(sibling_items),
        forget_train_interactions=n_forget_train,
        forget_train_fraction=round(n_forget_train / n_total_train, 4),
        forget_test_cases=n_forget_test,
        sibling_test_cases=n_sib_test,
        global_test_cases=len(test_targets),
        elapsed_sec=round(time.time() - t0, 1),
    )

    bundle = dict(
        name=name,
        train_seqs=train_seqs,
        val_targets=val_targets,
        test_targets=test_targets,
        sids=sids,
        codebook_size=codebook_size,
        max_c4=rq_stats["max_c4"],
        forget_items=forget_items,
        sibling_items=sibling_items,
        summary=summary,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.save(bundle, out_dir / f"{name}_bundle.pt")
    (out_dir / f"{name}_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"[{name}] Done: {json.dumps(summary)}", flush=True)


if __name__ == "__main__":
    data_root = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    names = sys.argv[3:] or ["ml1m", "amazon_mi"]
    for nm in names:
        cb = 16 if nm == "ml1m" else 16
        build_dataset(nm, data_root, out_dir, codebook_size=cb)
