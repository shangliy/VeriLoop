# Local exploratory plan before scoring

Inputs SNAP CollegeMsg.txt.gz and email-Eu-core-temporal.txt.gz. Exclude loops. Split each at midpoint of elapsed time, boundary goes to late. Require at least one message each direction in a window for a tie. Weight by total messages in both directions. Fix late graph, including nodes that become isolated. Report size of largest connected component divided by initial late largest component. No real interventions.

For each ranking universe delete 0%,10%,...,100% (floor) of its ties, average the nine interior points. Use shared shuffled tie order for ascending counts (weak), descending (strong) and random over 20 seeds starting at 701, sorted input edges. Delta = strong-first retained fraction minus weak-first retained fraction. Positive means removing weak ties is more disruptive. Report random minus weak too. Seeds measure tie resolution, not independent networks.

1. Late weights, late ties (retrospective reference).
2. Early weights, early ties. Count every attempted removal. Missing ties cost one attempt. Report realized fraction of attempts at 50%.
3. Early weights, intersection of early and late. Removal budgets equal by realized count across policies. Nonpersistent late edges remain. This is an oracle diagnostic.
4. Late weights on the same intersection. Separates stale ordering from restricted scope.

Require reference delta >= 0.02 in both networks to pursue the premise. Then require reference minus historical delta >= 0.02 in both for the transfer-gap proposal. Two percentage points of initial component size averaged over the grid is a screening threshold, not a significance test. Different universe sizes confound direct effects. No causal or population claim. Check direction at a second split (40% elapsed time) without changing primary decision.
