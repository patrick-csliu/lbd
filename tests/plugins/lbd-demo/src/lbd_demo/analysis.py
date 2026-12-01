"""The demo's analysis (Explore → Processing → Analysis): a made-up "peak fit" that returns fixed
numbers per trace, with one row that fails on purpose (to check how LBD shows a failed row)."""


def peak_fit(grid=None, fit_range=None, background="constant", ctx=None):
    return {
        "rows": [
            {"centre": (7.00012e9, 3e3), "width": (0.58e6, 0.02e6)},
            {"centre": (7.00011e9, 3e3), "width": (0.59e6, 0.02e6)},
            {"error": "2 points in the fit range; this fit needs at least 6"},
        ]
    }
