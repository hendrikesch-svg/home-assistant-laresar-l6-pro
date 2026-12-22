EMPTY_LABELS = ("Keine Staubabsaugung", "Nach jeder Reinigung", "Nach jeder 2. Reinigung", "Nach jeder 3. Reinigung")

SETTINGS = {
    "empty_frequency": (
        136,
        "Station · Absaughäufigkeit",
        "vacuum",
        {f"Stufe {i}": str(i) for i in range(4)},
    ),
    "mop_only": (141, "Reinigung · Nur wischen", "water", {"Ein": True, "Aus": False}),
    "custom_rooms": (
        144,
        "Reinigung · Individueller Raummodus",
        "floor-plan",
        {"Ein": True, "Aus": False},
    ),
    "fan": (
        109,
        "Saugstärke",
        "fan",
        {"Leicht": "quiet", "Normal": "auto", "Stark": "strong", "Sehr stark": "max"},
    ),
    "water": (
        110,
        "Wassermenge",
        "water",
        {"Niedrig": "low", "Mittel": "mid", "Hoch": "high"},
    ),
    "volume": (114, "Sprachlautstärke", "volume-high", {str(i): i for i in range(11)}),
    "boost_signal": (137, "Teppichbooster", "rug", {"Ein": True, "Aus": False}),
    "y_signal": (
        139,
        "Intensivreinigung (Y-Modus)",
        "routes",
        {"Ein": True, "Aus": False},
    ),
    "depth_signal": (
        142,
        "Tiefenreinigung",
        "layers-outline",
        {"Ein": True, "Aus": False},
    ),
}


def reported(v):
    return ("Ein" if v else "Aus") if type(v) is bool else v
