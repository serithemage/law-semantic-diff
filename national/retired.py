"""Laws an operator confirmed are no longer in force.

The daily collection stops when a law leaves the current list, because a broken
list and a repeal look the same. An entry here records the review and lets the
next edition drop that law. The value is the official ground for the removal.
"""

RETIRED = {
    # Checked 2026-12-26: lawSearch target=eflaw lists MST 238463 as 연혁.
    "014212": "부칙 <제877호, 2021.12.24> 제2조: 공포한 날부터 5년간 효력 (2026-12-23 만료)",
}
