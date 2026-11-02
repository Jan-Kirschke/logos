"""Calculation of the Source Trust Score (STS) for versioned sources."""

from __future__ import annotations

import math
from datetime import datetime

from .schema import Source


class SourceEvaluator:
    """Evaluates information source credibility and calculates a normalized score [0.0, 1.0]."""

    def __init__(self, citation_saturation_k: int = 500, time_decay_lambda: float = 0.05):
        self.k = citation_saturation_k
        self.lam = time_decay_lambda

        # Dimension weights (Sum = 1.0)
        self.w_type = 0.4
        self.w_cite = 0.3
        self.w_time = 0.1
        self.w_auth = 0.2

    def calculate_sts(self, source: Source, *, as_of: datetime | None = None) -> float:
        """Calculate STS using one explicit reference date when supplied."""
        # 1. Source Type Base Score (T_type)
        type_scores = {
            "academic_paper": 1.0,
            "manual": 0.8,
            "preprint": 0.7,
            "blog": 0.4,
            "social_media": 0.1,
        }
        t_type = type_scores.get(source.type.lower(), 0.1)

        # 2. Citation Saturation Value (C_cite)
        citations = source.metrics.citations
        if citations <= 0:
            c_cite = 0.0
        else:
            c_cite = min(1.0, math.log(1 + citations) / math.log(1 + self.k))

        # 3. Recency / Age Factor (R_time)
        as_of = as_of or datetime.now()
        try:
            pub_year = datetime.strptime(source.publish_date, "%Y-%m-%d").year
        except ValueError:
            try:
                # Robust fallback for years, e.g., "2017" or " 2017 "
                pub_year = int(source.publish_date.strip())
            except ValueError:
                pub_year = as_of.year

        age_years = max(0, as_of.year - pub_year)
        r_time = math.exp(-self.lam * age_years)

        # 4. Author / Domain Authority (A_auth)
        if source.type.lower() == "academic_paper":
            # For papers, we use the journal impact factor, normalized to max 20.0
            a_auth = min(1.0, source.metrics.impact_factor / 20.0)
        else:
            # For web/manual domains, we use the Domain Authority (0 - 100)
            a_auth = source.metrics.domain_authority / 100.0

        # Calculate weighted sum
        sts = (
            self.w_type * t_type
            + self.w_cite * c_cite
            + self.w_time * r_time
            + self.w_auth * a_auth
        )

        # Enforce bounds [0.01, 1.0] and round to 3 decimal places
        return round(max(0.01, min(1.0, sts)), 3)
