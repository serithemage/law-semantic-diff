"""Independent, Python expectations for the five project scenarios only."""


def expected(name, x):
    if name == "benefit":
        return [
            x["age"] >= 65 and x["income"] < 50_000_000,
            x["age"] >= 63 and x["income"] < 45_000_000,
        ]
    if name == "transition":
        starts = 90 if x["existing"] else 0
        before = x["income"] < 50_000_000
        return [before, before if x["day"] < starts else x["income"] < 45_000_000]
    if name == "grant":
        if x["fraud"]:
            return [False, False]
        before = not x["suspended"] and x["years"] >= 3 and x["points"] >= 80
        return [before, x["points"] > 60 if x["waiver"] else before]
    if name == "candidacy":
        if x["paragraph"] == 1:
            return [x["age"] >= 40] * 2
        return [x["age"] >= 25, x["age"] >= 18]
    if name == "local":
        resident = (
            bool(x["registered_since_roll"])
            if x["special_return"]
            else x["registration_days"] >= 60
        )
        if not (resident and x["citizen"]):
            return [False, False]
        return [x["age"] >= 25, x["age"] >= (25 if x["days_from_effect"] < 0 else 18)]
    raise ValueError("missing independent reference")
