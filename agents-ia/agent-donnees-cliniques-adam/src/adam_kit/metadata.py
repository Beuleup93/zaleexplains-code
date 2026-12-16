"""Dictionnaire de données : ce que signifie chaque variable. C'est ce qu'on donne à l'assistant pour qu'il ne devine pas."""

LABELS = {
    "adsl": {
        "STUDYID": "Identifiant de l'étude", "USUBJID": "Identifiant unique du sujet",
        "SUBJID": "Identifiant du sujet dans l'étude", "SITEID": "Centre investigateur", "AGE": "Âge (années)",
        "SEX": "Sexe (F/M)", "RACE": "Origine", "TRT01P": "Bras de traitement PLANIFIÉ (randomisation)",
        "TRT01PN": "Bras planifié (code numérique)", "TRT01A": "Bras de traitement REÇU (vide si jamais traité)",
        "TRT01AN": "Bras reçu (code numérique)", "ITTFL": "Population en intention de traiter (Y/N)",
        "SAFFL": "Population de sécurité : a reçu au moins une dose (Y/N)", "TRTSDT": "Date de la première dose",
        "TRTEDT": "Date de la dernière dose", "EOSSTT": "Statut de fin d'étude (COMPLETED / DISCONTINUED)",
        "DCSREAS": "Raison d'arrêt",
    },
    "adex": {
        "STUDYID": "Identifiant de l'étude", "USUBJID": "Identifiant unique du sujet",
        "PARAMCD": "Code du paramètre : DOSE (une ligne par administration) ou CUMDOSE (une ligne récapitulative par sujet)",
        "PARAM": "Libellé du paramètre", "AVAL": "Valeur : dose en mg (vide si dose manquée), ou dose cumulée",
        "AVALU": "Unité de AVAL", "ADT": "Date de l'administration prévue", "AVISIT": "Visite",
        "DOSEFL": "Dose réellement administrée (Y) ou manquée (N) ; vide pour CUMDOSE",
        "TRT01P": "Bras planifié (copié depuis ADSL)", "TRT01A": "Bras reçu (copié depuis ADSL)",
        "SAFFL": "Population de sécurité (copié depuis ADSL)",
    },
}
