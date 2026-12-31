# Nested totals without double counting

Declare a closed partition: each unit can belong to exactly one leaf at the snapshot. Parent nodes comprise all and only their disjoint children. Add child bounds, then intersect with every eligible interval on the parent itself. A regional total and a site count are constraints on the same units. Never add them. If any interval empties, flag a conflict and stop. Not valid for arbitrary overlapping groups or mobile units without unique attribution.
