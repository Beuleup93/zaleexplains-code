"""Le contrat de données : ce qu'un fichier propre doit respecter.

C'est une entrée du système, comme dans une vraie équipe data : l'agent le lit pour savoir ce qu'on attend, et le
validateur le fait respecter. Il décrit des règles générales (types, plages, catégories autorisées), JAMAIS les défauts
précis qu'on a injectés dans le fichier de démonstration.
"""

from __future__ import annotations

STATIONS = ["Bellecour", "Part-Dieu", "Perrache", "Confluence", "Croix-Rousse", "Vieux Lyon", "Gerland", "Brotteaux"]
USER_TYPES = ["abonné", "occasionnel"]

CONTRACT: dict = {
    "description": "Trajets d'un service de vélos en libre-service. Une ligne par trajet.",
    "key": "trip_id",
    "date_format": "YYYY-MM-DD",
    "date_range": ["2024-01-01", "2025-12-31"],
    "columns": {
        "trip_id": {"type": "integer", "unique": True},
        "trip_date": {"type": "date"},
        "station": {"type": "category", "allowed": STATIONS},
        "user_type": {"type": "category", "allowed": USER_TYPES},
        "duration_min": {"type": "float", "min": 1, "max": 480, "unit": "minutes"},
        "distance_km": {"type": "float", "min": 0.1, "max": 60, "unit": "kilomètres"},
        "price_eur": {"type": "float", "min": 0.01, "max": 100, "unit": "euros", "note": "toujours strictement positif"},
        "rider_age": {"type": "integer", "min": 14, "max": 90},
    },
    "required_columns": ["trip_id", "trip_date", "station", "user_type", "duration_min", "distance_km", "price_eur", "rider_age"],
    "min_row_retention": 0.95,  # après suppression des doublons exacts, on garde au moins 95 % des lignes
}
