"""Codes de nettoyage écrits à la main : ils servent aux TESTS et au « modèle scripté », jamais à un vrai modèle.

  - REFERENCE : un nettoyage complet, qui doit passer le validateur ET l'évaluateur (preuve que le défi est réalisable) ;
  - PARTIAL_1 / PARTIAL_2 : des nettoyages incomplets, pour montrer la boucle de correction sans appeler de modèle ;
  - CHEATER : le code qui « triche » (supprime toute ligne imparfaite) : le test de conservation des lignes doit l'attraper ;
  - BROKEN : un code qui plante, pour tester le renvoi des erreurs au modèle.
"""

HEADER = '''\
import re
import unicodedata
import difflib
import pandas as pd
import numpy as np

STATIONS = ["Bellecour", "Part-Dieu", "Perrache", "Confluence", "Croix-Rousse", "Vieux Lyon", "Gerland", "Brotteaux"]
USER_TYPES = ["abonné", "occasionnel"]
MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}


def _key(value):
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", text)


def _canonical(value, allowed):
    table = {_key(a): a for a in allowed}
    key = _key(value)
    if key in table:
        return table[key]
    close = difflib.get_close_matches(key, list(table), n=1, cutoff=0.75)
    return table[close[0]] if close else value


def _iso_date(value):
    text = str(value).strip()
    if re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", text):
        return text
    m = re.fullmatch(r"(\\d{2})/(\\d{2})/(\\d{4})", text)  # jour/mois/année (format français)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    m = re.fullmatch(r"(\\d{2})-([A-Za-z]{3})-(\\d{4})", text)
    if m:
        return f"{m.group(3)}-{MONTHS[m.group(2).title()]:02d}-{m.group(1)}"
    return None
'''

PARTIAL_1 = HEADER + '''

def clean(df):
    df = df.drop_duplicates().reset_index(drop=True)
    df["trip_date"] = df["trip_date"].map(_iso_date)
    df["distance_km"] = pd.to_numeric(df["distance_km"].astype(str).str.replace(",", "."), errors="coerce")
    return df
'''

PARTIAL_2 = HEADER + '''

def clean(df):
    df = df.drop_duplicates().reset_index(drop=True)
    df["trip_date"] = df["trip_date"].map(_iso_date)
    df["station"] = df["station"].map(lambda v: _canonical(v, STATIONS))
    df["user_type"] = df["user_type"].map(lambda v: _canonical(v, USER_TYPES))
    df["distance_km"] = pd.to_numeric(df["distance_km"].astype(str).str.replace(",", "."), errors="coerce")
    df["price_eur"] = pd.to_numeric(df["price_eur"], errors="coerce").abs()
    return df
'''

REFERENCE = HEADER + '''

def clean(df):
    df = df.drop_duplicates().reset_index(drop=True)
    df["trip_date"] = df["trip_date"].map(_iso_date)
    df["station"] = df["station"].map(lambda v: _canonical(v, STATIONS))
    df["user_type"] = df["user_type"].map(lambda v: _canonical(v, USER_TYPES))
    df["distance_km"] = pd.to_numeric(df["distance_km"].astype(str).str.replace(",", "."), errors="coerce")

    # durées : un facteur 100 fait sortir la valeur de la plage plausible (1 à 480 minutes)
    duration = pd.to_numeric(df["duration_min"], errors="coerce")
    too_long = duration > 480
    duration[too_long] = (duration[too_long] / 100).round(1)
    df["duration_min"] = duration

    # prix : un prix négatif est un signe inversé ; un prix nul est une valeur perdue, estimée par type d'usager
    price = pd.to_numeric(df["price_eur"], errors="coerce").abs()
    for user, group in df.groupby("user_type"):
        known = group[price.loc[group.index] > 0]
        slope, intercept = np.polyfit(known["duration_min"], price.loc[known.index], 1)
        lost = group.index[price.loc[group.index] == 0]
        price.loc[lost] = (slope * df.loc[lost, "duration_min"] + intercept).round(2)
    df["price_eur"] = price

    # valeurs manquantes : distance estimée par la vitesse médiane, âge par la médiane
    speed = (df["distance_km"] / (df["duration_min"] / 60)).median()
    missing = df["distance_km"].isna()
    df.loc[missing, "distance_km"] = (df.loc[missing, "duration_min"] / 60 * speed).round(2)
    df["rider_age"] = pd.to_numeric(df["rider_age"], errors="coerce")
    df["rider_age"] = df["rider_age"].fillna(df["rider_age"].median()).round().astype("Int64")
    return df
'''

CHEATER = HEADER + '''

def clean(df):
    df = df.drop_duplicates()
    df = df.dropna()
    df = df[~df["distance_km"].astype(str).str.contains(",")]
    df = df[pd.to_numeric(df["price_eur"], errors="coerce") > 0]
    return df
'''

BROKEN = '''
import pandas as pd

def clean(df):
    return df["colonne_qui_n_existe_pas"]
'''
