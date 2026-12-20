"""TIGER-style Causal Transformer Generative Recommender (FlashAttention SDPA + Right-Padding + Exact Prefix-Trie Beam Search)."""

from collections import defaultdict
import torch
import torch.nn as nn
import torch.nn.functional as F


class SIDTokenizer:
    """Maps 4-token Semantic IDs (c1, c2, c3, c4) to offset vocabulary IDs and maintains exact prefix trie."""

    def __init__(self, sids: list[tuple[int, int, int, int]], codebook_size: int, max_c4: int):
        self.sids = [tuple(int(x) for x in s) for s in sids]
        self.codebook_size = codebook_size
        self.max_c4 = max_c4
        self.pad_id = 0
        self.offsets = [1, 1 + codebook_size, 1 + 2 * codebook_size, 1 + 3 * codebook_size]
        self.vocab_size = 1 + 3 * codebook_size + max_c4 + 1
        self.bos_id = self.vocab_size - 1

        self.item_tokens = [self.encode_sid(s) for s in self.sids]
        self.sid_to_item = {self.encode_sid(s): idx for idx, s in enumerate(self.sids)}

        self.trie_l0 = sorted({t[0] for t in self.item_tokens})
        self.trie_l1 = defaultdict(set)
        self.trie_l2 = defaultdict(set)
        self.trie_l3 = defaultdict(set)
        for t in self.item_tokens:
            self.trie_l1[t[0]].add(t[1])
            self.trie_l2[(t[0], t[1])].add(t[2])
            self.trie_l3[(t[0], t[1], t[2])].add(t[3])
        self.trie_l1 = {k: sorted(v) for k, v in self.trie_l1.items()}
        self.trie_l2 = {k: sorted(v) for k, v in self.trie_l2.items()}
        self.trie_l3 = {k: sorted(v) for k, v in self.trie_l3.items()}

    def encode_sid(self, sid: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        return (
            self.offsets[0] + sid[0],
            self.offsets[1] + sid[1],
            self.offsets[2] + sid[2],
            self.offsets[3] + sid[3],
        )

    def encode_history(self, items: list[int], max_items: int = 16) -> list[int]:
        recent = items[-max_items:]
        toks = [self.bos_id]
        for m in recent:
            toks.extend(self.item_tokens[m])
        return toks

    def level_slice(self, level: int) -> tuple[int, int]:
        start = self.offsets[level]
        size = self.max_c4 if level == 3 else self.codebook_size
        return start, start + size


class CausalBlock(nn.Module):
    """Pre-Norm causal Transformer block using native PyTorch SDPA (is_causal=True, zero NaNs with right-padding)."""

    def __init__(self, d_model: int, nhead: int, dim_ff: int, dropout: float):
        super().__init__()
        self.nhead = nhead
        self.head_dim = d_model // nhead
        self.ln1 = nn.LayerNorm(d_model)
        self.qkv = nn.Linear(d_model, 3 * d_model)
        self.proj = nn.Linear(d_model, d_model)
        self.drop = nn.Dropout(dropout)
        self.ln2 = nn.LayerNorm(d_model)
        self.ff = nn.Sequential(
            nn.Linear(d_model, dim_ff),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(dim_ff, d_model),
            nn.Dropout(dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, C = x.shape
        h = self.ln1(x)
        qkv = self.qkv(h).view(B, T, 3, self.nhead, self.head_dim)
        q, k, v = qkv.unbind(dim=2)
        q, k, v = q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2)
        attn = F.scaled_dot_product_attention(
            q, k, v, dropout_p=(self.drop.p if self.training else 0.0), is_causal=True
        )
        attn = attn.transpose(1, 2).contiguous().view(B, T, C)
        x = x + self.drop(self.proj(attn))
        x = x + self.ff(self.ln2(x))
        return x


class SIDTransformer(nn.Module):
    """Causal Transformer for autoregressive Semantic-ID next-item generation (right-padded)."""

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 128,
        nhead: int = 4,
        num_layers: int = 4,
        dim_feedforward: int = 256,
        dropout: float = 0.1,
        max_len: int = 80,
    ):
        super().__init__()
        self.vocab_size = vocab_size
        self.max_len = max_len
        self.tok_emb = nn.Embedding(vocab_size, d_model, padding_idx=0)
        self.pos_emb = nn.Embedding(max_len, d_model)
        self.drop = nn.Dropout(dropout)
        self.blocks = nn.ModuleList(
            [CausalBlock(d_model, nhead, dim_feedforward, dropout) for _ in range(num_layers)]
        )
        self.ln_f = nn.LayerNorm(d_model)
        self.head = nn.Linear(d_model, vocab_size, bias=False)
        self.head.weight = self.tok_emb.weight

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        B, T = input_ids.shape
        pos = torch.arange(T, device=input_ids.device).unsqueeze(0)
        x = self.drop(self.tok_emb(input_ids) + self.pos_emb(pos))
        for blk in self.blocks:
            x = blk(x)
        return self.head(self.ln_f(x))


def gather_last4_logits(logits: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
    """Gather exact logits at positions [L-4, L-3, L-2, L-1] for right-padded sequences of length L."""
    B, _, V = logits.shape
    offsets = torch.arange(-4, 0, device=logits.device).unsqueeze(0)  # [1, 4]
    idx = (lengths.unsqueeze(1) + offsets).unsqueeze(-1).expand(B, 4, V)  # [B, 4, V]
    return logits.gather(1, idx)


@torch.no_grad()
def beam_search_top_k(
    model: SIDTransformer,
    tokenizer: SIDTokenizer,
    histories: list[list[int]],
    max_hist_items: int = 16,
    beam_size: int = 16,
    top_k: int = 10,
    batch_size: int = 256,
    device: str = "cuda",
) -> list[list[int]]:
    """Exact prefix-trie constrained 4-step beam search (right-padded, native SDPA)."""
    model.eval()
    results = []
    l0_valid = torch.tensor(tokenizer.trie_l0, dtype=torch.long, device=device)

    for start in range(0, len(histories), batch_size):
        batch_h = histories[start : start + batch_size]
        B = len(batch_h)
        encoded = [tokenizer.encode_history(h, max_items=max_hist_items) for h in batch_h]
        lengths = torch.tensor([len(x) for x in encoded], dtype=torch.long, device=device)
        L_max = int(lengths.max().item())
        inp = torch.zeros((B, L_max + 3), dtype=torch.long, device=device)
        for i, seq in enumerate(encoded):
            inp[i, : len(seq)] = torch.tensor(seq, dtype=torch.long, device=device)

        # Step 0: predict c1 at position lengths - 1
        with torch.amp.autocast("cuda", enabled=(device == "cuda"), dtype=torch.float16):
            out0 = model(inp[:, :L_max]).float()
        row_idx = torch.arange(B, device=device)
        logits0 = out0[row_idx, lengths - 1, :]  # [B, V]
        logp0 = F.log_softmax(logits0[:, l0_valid], dim=-1)
        k0 = min(beam_size, len(l0_valid))
        scores0, idx0 = torch.topk(logp0, k=k0, dim=-1)
        tok0 = l0_valid[idx0]  # [B, k0]

        # Maintain [B, K_cur, L_max+3] right-padded tensor, writing generated tokens right at lengths + step - 1
        cur_inp = inp.unsqueeze(1).expand(B, k0, L_max + 3).clone()
        b_idx = torch.arange(B, device=device).unsqueeze(1).expand(B, k0)
        k_idx = torch.arange(k0, device=device).unsqueeze(0).expand(B, k0)
        cur_inp[b_idx, k_idx, lengths.unsqueeze(1)] = tok0
        cur_scores = scores0
        cur_paths = tok0.unsqueeze(-1)  # [B, k0, 1]

        for step in (1, 2, 3):
            K_cur = cur_paths.size(1)
            flat_inp = cur_inp[:, :, : L_max + step].reshape(B * K_cur, L_max + step)
            with torch.amp.autocast("cuda", enabled=(device == "cuda"), dtype=torch.float16):
                out = model(flat_inp).float()
            pos_flat = (lengths.unsqueeze(1).expand(B, K_cur) + step - 1).reshape(B * K_cur)
            logits = out[torch.arange(B * K_cur, device=device), pos_flat, :].view(B, K_cur, -1)
            lo, hi = tokenizer.level_slice(step)
            lvl_logp = F.log_softmax(logits[:, :, lo:hi], dim=-1)

            next_scores_list = []
            next_paths_list = []
            cur_paths_cpu = cur_paths.cpu().tolist()
            cur_scores_cpu = cur_scores.cpu().tolist()
            lvl_logp_cpu = lvl_logp.cpu().tolist()

            for b in range(B):
                cands = []
                for k_i in range(K_cur):
                    prefix = tuple(cur_paths_cpu[b][k_i])
                    if step == 1:
                        valid = tokenizer.trie_l1.get(prefix[0], ())
                    elif step == 2:
                        valid = tokenizer.trie_l2.get(prefix, ())
                    else:
                        valid = tokenizer.trie_l3.get(prefix, ())
                    base_sc = cur_scores_cpu[b][k_i]
                    row_lp = lvl_logp_cpu[b][k_i]
                    for vtok in valid:
                        cands.append((base_sc + row_lp[vtok - lo], prefix + (vtok,)))
                cands.sort(key=lambda x: x[0], reverse=True)
                top_c = cands[:beam_size]
                while len(top_c) < beam_size:
                    top_c.append((-1e9, top_c[-1][1]))
                next_scores_list.append([c[0] for c in top_c])
                next_paths_list.append([list(c[1]) for c in top_c])

            cur_scores = torch.tensor(next_scores_list, dtype=torch.float32, device=device)
            cur_paths = torch.tensor(next_paths_list, dtype=torch.long, device=device)  # [B, beam, step+1]
            if step < 3:
                cur_inp = inp.unsqueeze(1).expand(B, beam_size, L_max + 3).clone()
                b_idx = torch.arange(B, device=device).unsqueeze(1).expand(B, beam_size)
                k_idx = torch.arange(beam_size, device=device).unsqueeze(0).expand(B, beam_size)
                for s_i in range(step + 1):
                    cur_inp[b_idx, k_idx, lengths.unsqueeze(1) + s_i] = cur_paths[:, :, s_i]

        paths_cpu = cur_paths.cpu().tolist()
        for b in range(B):
            seen = set()
            preds = []
            for p in paths_cpu[b]:
                item_id = tokenizer.sid_to_item.get(tuple(p))
                if item_id is not None and item_id not in seen:
                    seen.add(item_id)
                    preds.append(item_id)
                    if len(preds) == top_k:
                        break
            results.append(preds)
    return results


@torch.no_grad()
def compute_target_nll(
    model: SIDTransformer,
    tokenizer: SIDTokenizer,
    examples: list[tuple[list[int], int]],
    max_hist_items: int = 16,
    batch_size: int = 512,
    device: str = "cuda",
):
    """Compute exact per-example and per-level (c1, c2, c3, c4) negative log-likelihood (right-padded, zero NaNs)."""
    model.eval()
    all_nll = []
    level_sums = [0.0, 0.0, 0.0, 0.0]
    count = 0
    for start in range(0, len(examples), batch_size):
        chunk = examples[start : start + batch_size]
        B = len(chunk)
        seqs, tgts, lens = [], [], []
        for h, y in chunk:
            htoks = tokenizer.encode_history(h, max_items=max_hist_items)
            ytoks = list(tokenizer.item_tokens[y])
            seq = htoks + ytoks[:-1]
            seqs.append(seq)
            tgts.append(ytoks)
            lens.append(len(seq))
        L = max(lens)
        inp = torch.zeros((B, L), dtype=torch.long, device=device)
        for i, s in enumerate(seqs):
            inp[i, : len(s)] = torch.tensor(s, dtype=torch.long, device=device)
        lengths = torch.tensor(lens, dtype=torch.long, device=device)
        with torch.amp.autocast("cuda", enabled=(device == "cuda"), dtype=torch.float16):
            logits = gather_last4_logits(model(inp), lengths).float()  # [B, 4, V]
        tgt_t = torch.tensor(tgts, dtype=torch.long, device=device)
        ex_nll = torch.zeros(B, device=device)
        for lvl in range(4):
            lo, hi = tokenizer.level_slice(lvl)
            lp = F.log_softmax(logits[:, lvl, lo:hi], dim=-1)
            nll_l = -lp.gather(1, (tgt_t[:, lvl] - lo).unsqueeze(1)).squeeze(1)
            ex_nll += nll_l
            level_sums[lvl] += float(nll_l.sum().item())
        all_nll.extend(ex_nll.cpu().tolist())
        count += B
    return all_nll, [round(s / max(count, 1), 4) for s in level_sums]
