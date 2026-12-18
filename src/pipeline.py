"""Nettoyage et calcul des indicateurs, partagés par le notebook et les tests.

Les règles métier sont ici, en fonctions courtes et testées
(``observatoire/tests/test_pipeline.py``). Le notebook se contente de les appeler,
d'afficher les contrôles et de commenter les résultats.

Principes :
- une ligne IRVE = un point de charge (PDC) ; ``nbre_pdc`` n'est jamais additionné ;
- un code commune absent, invalide ou hors référentiel n'est jamais attribué à un
  département : il est compté dans le rapport qualité ;
- une valeur SDES secrète ou non numérique reste manquante, jamais 0.
"""
from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from src.indicateurs import DEPS

VALEURS_VIDES = {"", "nan", "none", "null", "n/a", "na", "nd", "-", "non concerne", "non concerné"}
ARRONDISSEMENTS_PARIS = {f"751{n:02d}" for n in range(1, 21)}


# ---------------------------------------------------------------------------
# Lecture robuste des CSV
# ---------------------------------------------------------------------------
def normalise_texte(texte) -> str:
    """'Accès réservé' -> 'ACCES_RESERVE' : comparaison sans accents ni casse."""
    texte = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode().upper().strip()
    return re.sub(r"[^A-Z0-9]+", "_", texte).strip("_")


def format_csv(path: Path) -> tuple[str, str]:
    """Devine l'encodage et le séparateur à partir des 16 premiers Ko."""
    with open(path, "rb") as f:
        raw = f.read(16384)
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        enc = "utf-16"
    else:
        try:
            raw.decode("utf-8-sig")
            enc = "utf-8-sig"
        except UnicodeDecodeError:
            enc = "latin-1"
    sample = raw.decode(enc, errors="replace")
    premiere = sample.splitlines()[0] if sample else ""
    try:
        sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ";" if premiere.count(";") >= premiere.count(",") else ","
    return enc, sep


def lire_par_morceaux(path: Path, taille: int = 200_000):
    """Lit tout en texte (préserve les codes INSEE) et par morceaux (fichiers > 100 Mo)."""
    enc, sep = format_csv(path)
    return pd.read_csv(path, encoding=enc, sep=sep, dtype=str, chunksize=taille,
                       keep_default_na=False, low_memory=False)


def colonnes_csv(path: Path) -> list[str]:
    enc, sep = format_csv(path)
    return pd.read_csv(path, encoding=enc, sep=sep, nrows=0).columns.tolist()


def trouve_colonne(colonnes, options, imposee=None, obligatoire=True):
    """Trouve une colonne parmi des alias, sans tenir compte des accents ni de la casse."""
    colonnes = list(colonnes)
    if imposee:
        if imposee not in colonnes:
            raise ValueError(f"Colonne imposée {imposee!r} introuvable. Colonnes : {colonnes}")
        return imposee
    canon = {normalise_texte(c): c for c in colonnes}
    for option in options:
        if normalise_texte(option) in canon:
            return canon[normalise_texte(option)]
    if obligatoire:
        raise ValueError(f"Aucune colonne parmi {options}. En-têtes présents : {colonnes}")
    return None


def code_commune_valide(s: pd.Series) -> pd.Series:
    return s.astype(str).str.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", na=False)


def nettoie_code_commune(s: pd.Series) -> pd.Series:
    """Supprime espaces et '.0' (export tableur) ; complète 4 chiffres par un zéro."""
    s = s.fillna("").astype(str).str.strip().str.upper().str.replace(r"\.0$", "", regex=True)
    return s.where(~s.str.fullmatch(r"[0-9]{4}"), "0" + s)


def valeurs_numeriques(s: pd.Series) -> pd.Series:
    """'1 234', '1,5' -> nombres ; 'secret', 'nd' -> NaN (jamais 0)."""
    propre = (s.astype(str).str.strip().str.replace(" ", "", regex=False)
              .str.replace("\xa0", "", regex=False).str.replace(" ", "", regex=False)
              .str.replace(",", ".", regex=False))
    return pd.to_numeric(propre, errors="coerce")


def lire_dates(s: pd.Series) -> pd.Series:
    """Dates ISO (schéma IRVE) puis, à défaut, format français JJ/MM/AAAA."""
    s = s.fillna("").astype(str).str.strip()
    iso = pd.to_datetime(s.str[:10], format="%Y-%m-%d", errors="coerce")
    fr = pd.to_datetime(s.str[:10], format="%d/%m/%Y", errors="coerce")
    return iso.fillna(fr)


# ---------------------------------------------------------------------------
# Référentiels : communes (population) et surfaces (contours IGN)
# ---------------------------------------------------------------------------
def charger_referentiel_communes(path: Path) -> pd.DataFrame | None:
    """CSV code_commune, nom, departement, population (geo.api.gouv.fr / INSEE)."""
    if not Path(path).is_file():
        return None
    ref = pd.read_csv(path, dtype={"code_commune": str, "departement": str}, encoding="utf-8-sig")
    attendues = {"code_commune", "departement", "population"}
    if not attendues.issubset(ref.columns):
        raise ValueError(f"Référentiel communes incomplet, colonnes attendues : {attendues}")
    ref["code_commune"] = nettoie_code_commune(ref["code_commune"])
    ref["departement"] = ref["departement"].str.zfill(2)
    ref["population"] = pd.to_numeric(ref["population"], errors="coerce")
    return ref[ref["departement"].isin(DEPS)].copy()


def codes_reconnus(referentiel: pd.DataFrame | None) -> set[str] | None:
    """Codes communes acceptés ; les arrondissements de Paris sont des codes INSEE valides."""
    if referentiel is None:
        return None
    return set(referentiel["code_commune"]) | ARRONDISSEMENTS_PARIS


def _aire_anneau_km2(anneau) -> float:
    """Aire sphérique approchée d'un anneau lon/lat (formule de l'aire sur la sphère)."""
    rayon = 6371.0088
    total = 0.0
    for (lon1, lat1), (lon2, lat2) in zip(anneau[:-1], anneau[1:]):
        total += math.radians(lon2 - lon1) * (2 + math.sin(math.radians(lat1)) + math.sin(math.radians(lat2)))
    return abs(total) * rayon ** 2 / 2


def surfaces_departements_km2(geojson: dict | None) -> pd.Series:
    """Surface de chaque département à partir des contours GeoJSON (trous déduits)."""
    if not geojson:
        return pd.Series(dtype=float, name="surface_km2")
    surfaces = {}
    for feature in geojson["features"]:
        geom = feature["geometry"]
        polygones = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        aire = 0.0
        for poly in polygones:
            aire += _aire_anneau_km2([p[:2] for p in poly[0]])
            aire -= sum(_aire_anneau_km2([p[:2] for p in trou]) for trou in poly[1:])
        surfaces[str(feature["properties"]["code"])] = aire
    return pd.Series(surfaces, name="surface_km2")


# ---------------------------------------------------------------------------
# IRVE : points de charge publics
# ---------------------------------------------------------------------------
def nettoyer_irve(path: Path, referentiel: pd.DataFrame | None = None,
                  acces_public_seulement: bool = True) -> tuple[pd.DataFrame, dict]:
    """Retourne (un point de charge par ligne en IDF, mesures de qualité)."""
    m = {"lignes_france": 0, "code_commune_absent_france": 0, "code_commune_invalide_france": 0,
         "code_commune_hors_referentiel_idf": 0, "lignes_idf_avant_nettoyage": 0,
         "acces_reserve_exclus_idf": 0, "acces_non_renseigne_idf": 0,
         "sans_identifiant_idf": 0, "doublons_identifiant_idf": 0,
         "date_mise_en_service_manquante_idf": 0, "colonne_condition_acces": None}
    reconnus = codes_reconnus(referentiel)
    cols = None
    parties = []
    for morceau in lire_par_morceaux(path):
        if cols is None:
            c = morceau.columns
            if "error_type" in set(c) or "consolidation_status" in set(c):
                raise ValueError("irve_france.csv est le RAPPORT de consolidation, pas la base IRVE. "
                                 "Relancer : python telecharger_donnees.py --source irve --force")
            cols = {
                "commune": trouve_colonne(c, ["code_insee_commune", "code_commune_insee",
                                              "consolidated_code_insee_commune"]),
                "pdc": trouve_colonne(c, ["id_pdc_itinerance"], obligatoire=False),
                "local": trouve_colonne(c, ["id_pdc_local"], obligatoire=False),
                "station": trouve_colonne(c, ["id_station_itinerance", "id_station_local"], obligatoire=False),
                "acces": trouve_colonne(c, ["condition_acces"], obligatoire=False),
                "date": trouve_colonne(c, ["date_mise_en_service"], obligatoire=False),
                "maj": trouve_colonne(c, ["date_maj", "last_modified"], obligatoire=False),
                "lon": trouve_colonne(c, ["consolidated_longitude", "longitude"], obligatoire=False),
                "lat": trouve_colonne(c, ["consolidated_latitude", "latitude"], obligatoire=False),
                "xy": trouve_colonne(c, ["coordonneesXY", "coordonnees_xy"], obligatoire=False),
                "kw": trouve_colonne(c, ["puissance_nominale"], obligatoire=False),
            }
            if not cols["pdc"] and not cols["local"]:
                raise ValueError("Fichier IRVE sans identifiant de point de charge (id_pdc_itinerance / id_pdc_local).")
            m["colonne_condition_acces"] = cols["acces"]
        m["lignes_france"] += len(morceau)
        cc = nettoie_code_commune(morceau[cols["commune"]])
        m["code_commune_absent_france"] += int(cc.eq("").sum())
        m["code_commune_invalide_france"] += int((~code_commune_valide(cc) & cc.ne("")).sum())
        idf = code_commune_valide(cc) & cc.str[:2].isin(DEPS)
        df = morceau.loc[idf].copy()
        if df.empty:
            continue
        df["code_commune"] = cc[idf]
        m["lignes_idf_avant_nettoyage"] += len(df)
        if reconnus is not None:
            inconnu = ~df["code_commune"].isin(reconnus)
            m["code_commune_hors_referentiel_idf"] += int(inconnu.sum())
            df = df[~inconnu]
        if cols["acces"]:
            acces = df[cols["acces"]].map(normalise_texte)
            reserve = acces.str.contains("RESERVE", regex=False)
            m["acces_non_renseigne_idf"] += int(acces.eq("").sum())
            if acces_public_seulement:
                m["acces_reserve_exclus_idf"] += int(reserve.sum())
                df = df[~reserve]
        df["departement"] = df["code_commune"].str[:2]
        vide = lambda col: (df[col].fillna("").astype(str).str.strip()
                            .mask(lambda x: x.str.lower().isin(VALEURS_VIDES), "")
                            if col else pd.Series("", index=df.index))
        itin, local, station = vide(cols["pdc"]), vide(cols["local"]), vide(cols["station"])
        df["identifiant_pdc"] = np.where(itin.ne(""), "IT:" + itin,
                                         np.where(local.ne(""), "LOC:" + station + ":" + local, ""))
        m["sans_identifiant_idf"] += int(df["identifiant_pdc"].eq("").sum())
        df = df[df["identifiant_pdc"].ne("")].copy()
        df["date_mise_en_service"] = lire_dates(df[cols["date"]]) if cols["date"] else pd.NaT
        df["date_maj_pdc"] = lire_dates(df[cols["maj"]]) if cols["maj"] else pd.NaT
        df["lon"], df["lat"] = lire_coordonnees(df, cols)
        df["puissance_kw"] = lire_puissance(df[cols["kw"]]) if cols["kw"] else np.nan
        parties.append(df[["code_commune", "departement", "identifiant_pdc", "date_mise_en_service",
                           "date_maj_pdc", "lon", "lat", "puissance_kw"]])
    if not parties:
        raise ValueError("Aucun point de charge francilien exploitable. Vérifier le CSV IRVE.")
    irve = pd.concat(parties, ignore_index=True)
    # Un identifiant répété : on garde la mise à jour la plus récente.
    irve = irve.sort_values("date_maj_pdc", na_position="first", kind="stable")
    m["doublons_identifiant_idf"] = int(irve.duplicated("identifiant_pdc").sum())
    irve = irve.drop_duplicates("identifiant_pdc", keep="last").reset_index(drop=True)
    m["date_mise_en_service_manquante_idf"] = int(irve["date_mise_en_service"].isna().sum())
    m["points_exploitables_idf"] = len(irve)
    m["coordonnees_absentes_ou_hors_idf"] = int(irve["lat"].isna().sum())
    return irve, m


# Emprise de l'Île-de-France (avec marge) : un point hors de ce cadre n'est pas dessiné.
EMPRISE_IDF = {"lon": (1.40, 3.60), "lat": (48.10, 49.25)}


def lire_coordonnees(df: pd.DataFrame, cols: dict) -> tuple[pd.Series, pd.Series]:
    """Longitude/latitude : colonnes consolidées, sinon 'coordonneesXY' = "[lon, lat]"."""
    lon = valeurs_numeriques(df[cols["lon"]]) if cols.get("lon") else pd.Series(np.nan, index=df.index)
    lat = valeurs_numeriques(df[cols["lat"]]) if cols.get("lat") else pd.Series(np.nan, index=df.index)
    if cols.get("xy"):
        xy = df[cols["xy"]].fillna("").astype(str).str.extract(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)")
        lon = lon.fillna(pd.to_numeric(xy[0], errors="coerce"))
        lat = lat.fillna(pd.to_numeric(xy[1], errors="coerce"))
    dedans = lon.between(*EMPRISE_IDF["lon"]) & lat.between(*EMPRISE_IDF["lat"])
    return lon.where(dedans), lat.where(dedans)


def lire_puissance(s: pd.Series) -> pd.Series:
    """Puissance nominale en kW ; une valeur > 1 000 est supposée saisie en W."""
    kw = valeurs_numeriques(s)
    kw = kw.where(kw <= 1000, kw / 1000)
    return kw.where(kw > 0)


def exporter_bornes_json(irve: pd.DataFrame, chemin: Path) -> int:
    """Fichier compact pour la carte : [lat, lon, département, puissance kW] par point de charge."""
    geo = irve.dropna(subset=["lat", "lon"])
    points = [[round(a, 5), round(o, 5), d, (None if pd.isna(k) else round(float(k), 1))]
              for a, o, d, k in zip(geo["lat"], geo["lon"], geo["departement"], geo["puissance_kw"])]
    Path(chemin).write_text(json.dumps({"colonnes": ["lat", "lon", "departement", "puissance_kw"],
                                        "points": points}, separators=(",", ":")), encoding="utf-8")
    return len(points)


def points_en_service_au(irve: pd.DataFrame, annee: int) -> pd.Series:
    """Points datés mis en service avant le 1er janvier ``annee`` (survivants de l'instantané)."""
    date = pd.Timestamp(year=int(annee), month=1, day=1)
    avant = irve[irve["date_mise_en_service"] < date]
    return avant.groupby("departement")["identifiant_pdc"].nunique()


# ---------------------------------------------------------------------------
# SDES : parc de voitures particulières 100 % électriques
# ---------------------------------------------------------------------------
ALIAS_PARC = {
    "commune": ["COMMUNE_CODE", "CODE_COMMUNE", "CODE_INSEE_COMMUNE", "CODE_COMMUNE_INSEE", "CODGEO",
                "CODE_COMMUNE_DE_RESIDENCE", "COMMUNE", "COM", "INSEE_COM"],
    "annee": ["ANNEE", "ANNEE_REF", "ANNEE_REFERENCE", "MILLESIME", "DATE", "DATE_REFERENCE",
              "DATE_OBSERVATION"],
    "energie": ["CARBURANT", "CARBURANT_LIBELLE", "ENERGIE", "ENERGIE_LIBELLE", "TYPE_ENERGIE",
                "MOTORISATION", "MOTORISATION_LIBELLE"],
    "type": ["GENRE", "GENRE_LIBELLE", "CLASSE_VEHICULE", "TYPE_VEHICULE", "TYPE_VEHICULE_LIBELLE",
             "GENRE_VEHICULE", "CATEGORIE_VEHICULE", "CATEGORIE"],
    "effectif": ["PARC", "PARC_ROULANT", "NB_VEHICULES", "NOMBRE_VEHICULES", "NOMBRE", "EFFECTIF",
                 "NB", "VALEUR"],
}
# "2024", "PARC_2024", "PARC_AU_01_01_2024", "NB_VEHICULES_2024"… : une colonne par année.
MOTIF_ANNEE_LARGE = re.compile(r"^(?:(?:PARC|NB|NOMBRE|ANNEE|VEHICULES|EFFECTIF)[A-Z0-9_]*_)?(20[0-4][0-9])$")


def colonnes_parc(colonnes, imposees: dict | None = None) -> dict:
    """Identifie les colonnes du fichier SDES, en format long ou large (une colonne par année)."""
    imposees = imposees or {}
    larges = {c: int(MOTIF_ANNEE_LARGE.match(normalise_texte(c)).group(1))
              for c in colonnes if MOTIF_ANNEE_LARGE.match(normalise_texte(c))}
    out = {
        "commune": trouve_colonne(colonnes, ALIAS_PARC["commune"], imposees.get("commune")),
        "energie": trouve_colonne(colonnes, ALIAS_PARC["energie"], imposees.get("energie")),
        "type": trouve_colonne(colonnes, ALIAS_PARC["type"], imposees.get("type"), obligatoire=False),
    }
    if len(larges) >= 2 and not imposees.get("annee"):
        out["annees_larges"] = larges
    else:
        out["annee"] = trouve_colonne(colonnes, ALIAS_PARC["annee"], imposees.get("annee"))
        out["effectif"] = trouve_colonne(colonnes, ALIAS_PARC["effectif"], imposees.get("effectif"))
    return out


def est_electrique(s: pd.Series) -> pd.Series:
    """'Electrique', 'Électrique et hydrogène', 'EL' : oui ; hybrides (rechargeables ou non) : non."""
    t = s.fillna("").astype(str).map(normalise_texte)
    return t.str.contains(r"ELECTRI|^(?:EL|ELEC|EE)$", regex=True) & ~t.str.contains(r"HYBRID|PHEV|PLUG", regex=True)


def est_vp(s: pd.Series) -> pd.Series:
    t = s.fillna("").astype(str).map(normalise_texte)
    return t.str.contains(r"^VP$|VOITURE|PARTICULIER", regex=True)


def nettoyer_parc(path: Path, imposees: dict | None = None) -> tuple[pd.DataFrame, dict, dict]:
    """Retourne (parc VP électriques par commune et année, mesures, correspondance des colonnes)."""
    m = {"lignes_france": 0, "lignes_ve_vp_idf": 0, "effectifs_manquants_idf": 0,
         "communes_invalides_ve_vp": 0, "communes_sans_detail_000": 0, "type_absent_suppose_vp": False}
    mapping = None
    parties = []
    for morceau in lire_par_morceaux(path):
        if mapping is None:
            mapping = colonnes_parc(morceau.columns, imposees)
            m["type_absent_suppose_vp"] = mapping["type"] is None
        m["lignes_france"] += len(morceau)
        commune = nettoie_code_commune(morceau[mapping["commune"]])
        # Filtre géographique d'abord (rapide), puis motorisation et genre sur le sous-ensemble.
        idf = commune.str[:2].isin(DEPS)
        sel = morceau.loc[idf]
        garde = est_electrique(sel[mapping["energie"]])
        if mapping["type"]:
            garde &= est_vp(sel[mapping["type"]])
        sel = sel.loc[garde].copy()
        if m["lignes_france"] == len(morceau):  # premier morceau : valeurs vues, pour contrôle
            m["valeurs_energie_vues"] = sorted(morceau[mapping["energie"]].dropna().unique().tolist())[:30]
            if mapping["type"]:
                m["valeurs_genre_vues"] = sorted(morceau[mapping["type"]].dropna().unique().tolist())[:30]
        if sel.empty:
            continue
        sel["code_commune"] = commune.loc[sel.index]
        valide = code_commune_valide(sel["code_commune"])
        m["communes_invalides_ve_vp"] += int((~valide).sum())
        sel = sel[valide]
        m["communes_sans_detail_000"] += int(sel["code_commune"].str.endswith("000").sum())
        if "annees_larges" in mapping:
            long = sel.melt(id_vars="code_commune", value_vars=list(mapping["annees_larges"]),
                            var_name="colonne", value_name="brut")
            long["annee"] = long["colonne"].map(mapping["annees_larges"])
        else:
            long = pd.DataFrame({"code_commune": sel["code_commune"],
                                 "annee": pd.to_numeric(sel[mapping["annee"]].astype(str)
                                                        .str.extract(r"(20\d{2})", expand=False), errors="coerce"),
                                 "brut": sel[mapping["effectif"]]})
        long["effectif"] = valeurs_numeriques(long["brut"])
        m["lignes_ve_vp_idf"] += len(long)
        m["effectifs_manquants_idf"] += int(long["effectif"].isna().sum())
        long["departement"] = long["code_commune"].str[:2]
        parties.append(long.dropna(subset=["annee"])[["code_commune", "departement", "annee", "effectif"]])
    if not parties:
        raise ValueError("Aucune VP électrique trouvée : comparer les valeurs des colonnes énergie/type "
                         "avec est_electrique() et est_vp().")
    detail = pd.concat(parties, ignore_index=True)
    detail["annee"] = detail["annee"].astype(int)
    somme = lambda x: x.sum(min_count=1)  # une cellule secrète reste manquante
    commune = (detail.groupby(["departement", "code_commune", "annee"], as_index=False)
               .agg(vehicules_electriques=("effectif", somme)))
    return commune, m, mapping


def parc_par_departement(parc_commune: pd.DataFrame) -> pd.DataFrame:
    return (parc_commune.groupby(["departement", "annee"], as_index=False)
            .agg(vehicules_electriques=("vehicules_electriques", lambda x: x.sum(min_count=1)),
                 communes_valeur_manquante=("vehicules_electriques", lambda x: int(x.isna().sum()))))


def deux_annees_consecutives(parc_dep_annee: pd.DataFrame) -> tuple[int, int]:
    annees = sorted(parc_dep_annee["annee"].unique())
    paires = [(a - 1, a) for a in annees if a - 1 in annees]
    if not paires:
        raise ValueError("Il faut au moins deux années consécutives du parc VE.")
    return tuple(int(x) for x in paires[-1])


# ---------------------------------------------------------------------------
# Indicateurs départementaux
# ---------------------------------------------------------------------------
def _division(a, b, facteur=1.0):
    a, b = pd.to_numeric(a, errors="coerce"), pd.to_numeric(b, errors="coerce")
    return pd.Series(np.where(b > 0, a / b * facteur, np.nan), index=a.index)


def calculer_indicateurs(irve: pd.DataFrame, parc_dep_annee: pd.DataFrame, annee_precedente: int,
                         annee_recente: int, population: pd.Series | None = None,
                         surface_km2: pd.Series | None = None,
                         seuil_dates_manquantes: float = 0.10) -> tuple[pd.DataFrame, dict]:
    """Construit la table des 8 départements et précise la base du ratio points / VE.

    Le ratio utilise les points en service au 1er janvier de l'année du parc (dates alignées)
    si au plus ``seuil_dates_manquantes`` des points n'ont pas de date ; sinon l'instantané
    IRVE, pour ne pas sous-estimer l'équipement. Le choix est enregistré et affiché.
    """
    ind = pd.DataFrame(index=pd.Index(list(DEPS), name="departement"))
    ind["nom"] = ind.index.map(DEPS)
    ind["points_charge"] = irve.groupby("departement")["identifiant_pdc"].nunique()
    ind["points_charge_ref"] = points_en_service_au(irve, annee_recente)
    ind["points_charge_ref_precedent"] = points_en_service_au(irve, annee_precedente)
    sans_date = irve["date_mise_en_service"].isna().groupby(irve["departement"]).sum()
    ind["part_points_sans_date_pct"] = 100 * sans_date / ind["points_charge"]
    for col in ("points_charge", "points_charge_ref", "points_charge_ref_precedent"):
        ind[col] = ind[col].fillna(0)  # l'IRVE couvre toute la France : absence = 0 point
    ind["evolution_points_pct"] = 100 * (_division(ind["points_charge_ref"], ind["points_charge_ref_precedent"]) - 1)

    pivot = (parc_dep_annee[parc_dep_annee["annee"].isin([annee_precedente, annee_recente])]
             .pivot(index="departement", columns="annee", values="vehicules_electriques")
             .rename(columns={annee_precedente: "ve_precedent", annee_recente: "ve_recent"}))
    ind = ind.join(pivot)
    ind["evolution_ve_pct"] = 100 * (_division(ind["ve_recent"], ind["ve_precedent"]) - 1)
    ind["variation_ve_absolue"] = ind["ve_recent"] - ind["ve_precedent"]

    taux_sans_date = float(irve["date_mise_en_service"].isna().mean()) if len(irve) else 1.0
    aligne = taux_sans_date <= seuil_dates_manquantes
    numerateur = ind["points_charge_ref"] if aligne else ind["points_charge"]
    ind["points_pour_100_ve"] = _division(numerateur, ind["ve_recent"], 100)

    ind["population"] = population.reindex(ind.index) if population is not None else np.nan
    ind["surface_km2"] = surface_km2.reindex(ind.index) if surface_km2 is not None else np.nan
    ind["points_pour_10000_hab"] = _division(ind["points_charge"], ind["population"], 10_000)
    ind["ve_pour_1000_hab"] = _division(ind["ve_recent"], ind["population"], 1_000)
    ind["points_par_100_km2"] = _division(ind["points_charge"], ind["surface_km2"], 100)
    info = {"taux_points_sans_date": round(taux_sans_date, 4), "ratio_dates_alignees": aligne,
            "base_ratio": (f"points en service au 1er janvier {annee_recente} (dates alignées)" if aligne
                           else f"instantané IRVE ({taux_sans_date:.0%} des points sans date de mise en service)")}
    return ind.reset_index(), info


def date_extraction_irve(dossier_brut: Path, fichier_irve: Path) -> str:
    """Date de téléchargement IRVE (manifeste) ou, à défaut, date du fichier."""
    manifeste = Path(dossier_brut) / "sources_telechargement.json"
    try:
        info = json.loads(manifeste.read_text(encoding="utf-8"))
        date = info.get("fichiers", {}).get("irve", {}).get("date_utc") or info.get("date_telechargement_utc")
        if date:
            return str(date)[:10]
    except (OSError, ValueError):
        pass
    return pd.Timestamp(Path(fichier_irve).stat().st_mtime, unit="s").strftime("%Y-%m-%d")
