"""Télécharge les deux jeux officiels pour Projet IA S1 (connexion Internet requise)."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RACINE = Path(__file__).resolve().parent
BRUT = RACINE / "donnees_brutes"
BRUT.mkdir(exist_ok=True)

# Fiches officielles (les URLs des ressources IRVE sont découvertes dynamiquement).
JEU_IRVE = "beta-bases-nationales-des-points-de-recharge-pour-vehicules-electriques-en-france-irve"
JEU_IRVE_SECOURS = "base-nationale-des-irve-data-gouv-infrastructures-de-recharge-pour-vehicules-electriques-donnees-statiques"
BASE_DIDO = "https://data.statistiques.developpement-durable.gouv.fr/dido/api/v1/datafiles"
ID_PARC = "1582861b-e042-4490-9161-6429d8229703"
CODES_IDF = ["75", "77", "78", "91", "92", "93", "94", "95"]


def session_http():
    s = requests.Session()
    retry = Retry(total=4, connect=4, read=3, backoff_factor=1.5,
                  status_forcelist=[429, 500, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers.update({"User-Agent": "Projet-IA-S1-Ecole89/1.0 (academic open-data analysis)"})
    return s


def get_json(s, url):
    r = s.get(url, timeout=(20, 90))
    r.raise_for_status()
    return r.json()


# Fichier consolidé (une ligne par point de charge). Attention : la ressource
# "...-statique-rapport" est le RAPPORT d'erreurs de consolidation, pas les données.
URL_IRVE_CONSOLIDEE = "https://proxy.transport.data.gouv.fr/resource/consolidation-transport-irve-statique"
MOTS_EXCLUS = ("rapport", "report", "erreur", "error", "dynamique", "schema", "doc")

# En-têtes minimales attendues, pour refuser un fichier qui n'est pas le bon.
COLONNES_IRVE = ({"id_pdc_itinerance", "id_pdc_local"}, {"code_insee_commune", "consolidated_code_insee_commune"})


def irve_resource(s):
    """Choisit la ressource CSV consolidée, en écartant rapports et données dynamiques."""
    for dataset in (JEU_IRVE, JEU_IRVE_SECOURS):
        url = f"https://www.data.gouv.fr/api/1/datasets/{dataset}/"
        try:
            resources = get_json(s, url).get("resources", [])
        except Exception as exc:
            print(f"Catalogue IRVE temporairement indisponible ({dataset}): {exc}")
            continue
        candidats = []
        for r in resources:
            title, link = (r.get("title") or "").lower(), (r.get("url") or "").lower()
            if not link or any(m in title or m in link.split("/")[-1] for m in MOTS_EXCLUS):
                continue
            csv_ok = (r.get("format") or "").lower() == "csv" or link.split("?")[0].endswith(".csv") \
                or link.rstrip("/").endswith("consolidation-transport-irve-statique")
            if csv_ok and ("statique" in title or "statique" in link or "consolidation" in title):
                candidats.append((int(link.rstrip("/").endswith("irve-statique")),
                                  r.get("last_modified") or "", r))
        if candidats:
            r = sorted(candidats, key=lambda c: c[:2], reverse=True)[0][2]
            return r["url"], r.get("title", "Consolidation IRVE statique"), url
    print("Catalogue sans ressource exploitable : URL de consolidation connue utilisée.")
    return URL_IRVE_CONSOLIDEE, "Consolidation IRVE statique (transport.data.gouv.fr)", URL_IRVE_CONSOLIDEE


def entetes_csv(chemin):
    with open(chemin, "rb") as f:
        ligne = f.readline().decode("utf-8-sig", errors="replace").strip().lower()
    sep = ";" if ligne.count(";") > ligne.count(",") else ","
    return {c.strip().strip('"') for c in ligne.split(sep)}


def verifier_irve(chemin):
    """Lève une erreur si le fichier n'a pas les colonnes d'un fichier IRVE consolidé."""
    entetes = entetes_csv(chemin)
    manquants = [g for g in COLONNES_IRVE if not (g & entetes)]
    if manquants:
        raise RuntimeError("Ce fichier n'est pas la base IRVE consolidée (colonnes trouvées : "
                           f"{sorted(entetes)[:12]}…). Il manque l'une de {[sorted(g) for g in manquants]}.")


def parc_resource(s):
    meta_url = f"{BASE_DIDO}/{ID_PARC}"
    meta = get_json(s, meta_url)
    # Les filtres ne sont utilisés que si la métadonnée annonce précisément un CODE de département.
    cols = meta.get("columns") or meta.get("millesime", {}).get("columns") or []
    names = [x.get("name", "") if isinstance(x, dict) else str(x) for x in cols]
    filter_column = next((n for n in names if n.upper() in {
        "DEPARTEMENT_CODE", "CODE_DEPARTEMENT", "DEP_CODE", "CODE_DEP", "DPT_CODE"}), None)
    params = {"withColumnName": "true", "withColumnDescription": "false", "withColumnUnit": "false"}
    if filter_column:
        params[filter_column] = "in:" + ",".join(CODES_IDF)
        print(f"Filtre géographique DiDo appliqué : {filter_column} (8 départements)")
    else:
        print("Aucun code département certain dans les métadonnées : export national SDES puis filtrage dans le notebook.")
    # Sans paramètre "millesime", DiDo sert le dernier millésime publié.
    return f"{BASE_DIDO}/{ID_PARC}/csv", "Parc routier communal SDES (DiDo)", meta_url, params


def telecharge(s, url, destination, params=None, force=False, verifier=None):
    if destination.exists() and destination.stat().st_size and not force and verifier:
        try:
            verifier(destination)
        except RuntimeError as err:
            print(f"Fichier existant invalide, nouveau téléchargement : {err}")
            force = True
    if destination.exists() and destination.stat().st_size and not force:
        print(f"Déjà présent : {destination.name} ({destination.stat().st_size / 1e6:.1f} Mo). --force pour remplacer.")
        return "conservé"
    temp = destination.with_suffix(".csv.part")
    dig = hashlib.sha256()
    octets = 0
    try:
        with s.get(url, params=params, stream=True, timeout=(30, 240), allow_redirects=True) as rep:
            rep.raise_for_status()
            ctype = rep.headers.get("content-type", "").lower()
            if "text/html" in ctype or "application/json" in ctype:
                raise RuntimeError(f"Le serveur a retourné {ctype} au lieu d'un CSV : {rep.url}")
            print("Téléchargement :", rep.url.split("?")[0])
            with open(temp, "wb") as f:
                for part in rep.iter_content(chunk_size=1024 * 1024):
                    if part:
                        dig.update(part); f.write(part); octets += len(part)
                        if octets and (octets // (25*1024*1024)) != ((octets-len(part)) // (25*1024*1024)):
                            print(f"    {octets / (1024*1024):.0f} Mo reçus…")
        if octets < 100:
            raise RuntimeError(f"Fichier téléchargé anormalement petit ({octets} octets).")
        with open(temp, "rb") as f:
            head = f.read(512).strip().lower()
            if head.startswith((b"<!doctype", b"<html", b"{")):
                raise RuntimeError("Le contenu reçu n'est pas un CSV. Vérifier la source.")
        if verifier:
            verifier(temp)
        temp.replace(destination)
        print(f"OK : {destination.name} — {octets / 1e6:.1f} Mo — sha256 {dig.hexdigest()[:16]}…")
        return dig.hexdigest()
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def referentiel_communes(s, destination):
    """Population municipale INSEE des communes d'IDF via l'API officielle geo.api.gouv.fr."""
    url = "https://geo.api.gouv.fr/communes"
    params = {"codeRegion": "11", "fields": "code,nom,codeDepartement,population", "format": "json"}
    r = s.get(url, params=params, timeout=(20, 90))
    r.raise_for_status()
    communes = r.json()
    if len(communes) < 1200:
        raise RuntimeError(f"Référentiel incomplet : {len(communes)} communes reçues (≈1 265 attendues).")
    temp = destination.with_suffix(".csv.part")
    with open(temp, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code_commune", "nom", "departement", "population"])
        for c in communes:
            w.writerow([c["code"], c["nom"], c["codeDepartement"], c.get("population", "")])
    temp.replace(destination)
    print(f"OK : {destination.name} — {len(communes)} communes, population "
          f"{sum(c.get('population') or 0 for c in communes):,} habitants".replace(",", " "))
    return url, params


def main():
    p = argparse.ArgumentParser(description="Télécharger les données officielles IRVE, parc VE (SDES) et communes (INSEE)")
    p.add_argument("--source", choices=["toutes", "irve", "parc", "communes"], default="toutes")
    p.add_argument("--force", action="store_true", help="Remplacer les CSV déjà téléchargés")
    p.add_argument("--url-irve", help="URL directe d'un CSV IRVE (si la détection automatique échoue)")
    p.add_argument("--url-parc", help="URL directe d'un CSV SDES du parc (si l'identifiant DiDo a changé)")
    args = p.parse_args()
    s = session_http()
    manifeste_path = BRUT / "sources_telechargement.json"
    try:
        manifest = json.loads(manifeste_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"fichiers": {}}
    manifest.setdefault("fichiers", {})
    jobs = ["irve", "parc", "communes"] if args.source == "toutes" else [args.source]
    echecs = []
    for kind in jobs:
        maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            if kind == "communes":
                chemin = BRUT / "communes_idf.csv"
                if chemin.exists() and not args.force:
                    print(f"Déjà présent : {chemin.name}. --force pour remplacer.")
                    continue
                url, params = referentiel_communes(s, chemin)
                manifest["fichiers"]["communes"] = {
                    "titre": "Communes d'Île-de-France et population municipale (INSEE)", "url": url,
                    "parametres": params, "fichier": str(chemin.relative_to(RACINE)), "date_utc": maintenant,
                    "millesime_population": "dernières populations légales INSEE servies par geo.api.gouv.fr"}
                continue
            if kind == "irve":
                url, titre, fiche = (args.url_irve, "IRVE (URL fournie)", args.url_irve) if args.url_irve else irve_resource(s)
                params = None
            else:
                if args.url_parc:
                    url, titre, fiche, params = args.url_parc, "Parc SDES (URL fournie)", args.url_parc, None
                else:
                    url, titre, fiche, params = parc_resource(s)
            chemin = BRUT / ("irve_france.csv" if kind == "irve" else "parc_ve_france.csv")
            digest = telecharge(s, url, chemin, params, args.force,
                                verifier=verifier_irve if kind == "irve" else None)
            if digest != "conservé":
                manifest["fichiers"][kind] = {"titre": titre, "fiche": fiche, "url": url, "parametres": params,
                                              "fichier": str(chemin.relative_to(RACINE)), "sha256": digest,
                                              "date_utc": maintenant}
        except Exception as e:
            echecs.append(kind)
            print(f"ERREUR {kind.upper()} : {e}", file=sys.stderr)
    manifest["date_telechargement_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifeste_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    if echecs:
        print(f"\nÉchec pour : {', '.join(echecs)}. Téléchargement manuel possible depuis les fiches du README ; "
              "renommer le CSV (irve_france.csv / parc_ve_france.csv) et le placer dans donnees_brutes/.", file=sys.stderr)
        sys.exit(1)
    print("\nTerminé. Ouvrir 01_analyse_bornes_IDF.ipynb puis 02_ml_parc_ve.ipynb (Run All), "
          "ou lancer 04_EXECUTER_ANALYSES_WINDOWS.bat.")


if __name__ == "__main__":
    main()
