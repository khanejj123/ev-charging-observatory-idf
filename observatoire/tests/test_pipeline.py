"""Règles de nettoyage et de calcul (src/pipeline.py), sur de petits fichiers construits à la main."""
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from django.test import SimpleTestCase

from src import pipeline as pl


def ecrire(dossier, nom, lignes, sep=","):
    chemin = Path(dossier) / nom
    pd.DataFrame(lignes).to_csv(chemin, index=False, sep=sep)
    return chemin


def pdc(code, ident, acces="Accès libre", date="2024-03-01", maj="2026-01-01", local=""):
    return {"code_insee_commune": code, "id_pdc_itinerance": ident, "id_pdc_local": local,
            "id_station_itinerance": "ST", "condition_acces": acces,
            "date_mise_en_service": date, "date_maj": maj, "nbre_pdc": 10}


class IrveTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ref = pd.DataFrame({"code_commune": ["75056", "93008", "77288"],
                                 "departement": ["75", "93", "77"], "population": [10, 20, 30]})

    def tearDown(self):
        self.tmp.cleanup()

    def test_acces_reserve_exclu_et_compte(self):
        f = ecrire(self.tmp.name, "i.csv", [pdc("75056", "A"), pdc("75056", "B", acces="Accès réservé")])
        irve, m = pl.nettoyer_irve(f, self.ref)
        self.assertEqual(list(irve["identifiant_pdc"]), ["IT:A"])
        self.assertEqual(m["acces_reserve_exclus_idf"], 1)

    def test_codes_absents_invalides_hors_referentiel_jamais_attribues(self):
        f = ecrire(self.tmp.name, "i.csv", [pdc("", "A"), pdc("XX", "B"), pdc("75015", "C"),
                                            pdc("33063", "D"), pdc("75115", "E"), pdc("93008", "F")])
        irve, m = pl.nettoyer_irve(f, self.ref)
        self.assertEqual(sorted(irve["identifiant_pdc"]), ["IT:E", "IT:F"])  # arrondissement accepté
        self.assertEqual((m["code_commune_absent_france"], m["code_commune_invalide_france"],
                          m["code_commune_hors_referentiel_idf"]), (1, 1, 1))

    def test_doublon_garde_la_mise_a_jour_la_plus_recente_et_nbre_pdc_ignore(self):
        f = ecrire(self.tmp.name, "i.csv", [pdc("75056", "A", maj="2025-01-01", date="2020-01-01"),
                                            pdc("75056", "A", maj="2026-06-01", date="2021-01-01"),
                                            pdc("93008", "", local="L1")])
        irve, m = pl.nettoyer_irve(f, self.ref)
        self.assertEqual(len(irve), 2)  # et non 30 (nbre_pdc)
        self.assertEqual(m["doublons_identifiant_idf"], 1)
        self.assertEqual(irve.loc[irve["identifiant_pdc"] == "IT:A", "date_mise_en_service"].iloc[0],
                         pd.Timestamp("2021-01-01"))
        self.assertIn("LOC:ST:L1", set(irve["identifiant_pdc"]))

    def test_separateur_point_virgule_et_dates_francaises(self):
        f = ecrire(self.tmp.name, "i.csv", [pdc("75056", "A", date="15/03/2024")], sep=";")
        irve, _ = pl.nettoyer_irve(f, None)
        self.assertEqual(irve["date_mise_en_service"].iloc[0], pd.Timestamp("2024-03-15"))

    def test_points_en_service_au_premier_janvier(self):
        f = ecrire(self.tmp.name, "i.csv", [pdc("75056", "A", date="2024-06-01"), pdc("75056", "B", date="2025-06-01"),
                                            pdc("75056", "C", date="")])
        irve, m = pl.nettoyer_irve(f, self.ref)
        self.assertEqual(pl.points_en_service_au(irve, 2025).get("75"), 1)
        self.assertEqual(pl.points_en_service_au(irve, 2026).get("75"), 2)
        self.assertEqual(m["date_mise_en_service_manquante_idf"], 1)


class ParcTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_format_long_vp_electriques_seulement_et_secret_non_nul(self):
        f = ecrire(self.tmp.name, "p.csv", [
            {"COMMUNE_CODE": "75056", "ANNEE": 2025, "CARBURANT": "Electrique et hydrogène", "GENRE": "VP", "PARC": "1 000"},
            {"COMMUNE_CODE": "75056", "ANNEE": 2025, "CARBURANT": "Hybride rechargeable", "GENRE": "VP", "PARC": 500},
            {"COMMUNE_CODE": "75056", "ANNEE": 2025, "CARBURANT": "Electrique", "GENRE": "VUL", "PARC": 70},
            {"COMMUNE_CODE": "93008", "ANNEE": 2025, "CARBURANT": "Electrique", "GENRE": "VP", "PARC": "secret"},
        ])
        commune, m, _ = pl.nettoyer_parc(f)
        val = commune.set_index("code_commune")["vehicules_electriques"]
        self.assertEqual(val["75056"], 1000)
        self.assertTrue(np.isnan(val["93008"]))
        self.assertEqual(m["effectifs_manquants_idf"], 1)

    def test_format_large_une_colonne_par_annee_sans_genre(self):
        f = ecrire(self.tmp.name, "p.csv", [
            {"COMMUNE_CODE": "75056", "CARBURANT": "Electrique", "PARC_2024": 10, "PARC_2025": 15},
            {"COMMUNE_CODE": "75056", "CARBURANT": "Diesel", "PARC_2024": 99, "PARC_2025": 99},
        ])
        commune, m, mapping = pl.nettoyer_parc(f)
        self.assertIn("annees_larges", mapping)
        self.assertTrue(m["type_absent_suppose_vp"])
        self.assertEqual(dict(zip(commune["annee"], commune["vehicules_electriques"])), {2024: 10, 2025: 15})

    def test_annees_consecutives_obligatoires(self):
        df = pd.DataFrame({"departement": "75", "annee": [2020, 2022], "vehicules_electriques": [1, 2]})
        with self.assertRaises(ValueError):
            pl.deux_annees_consecutives(df)
        df = pd.DataFrame({"departement": "75", "annee": [2020, 2023, 2024], "vehicules_electriques": [1, 2, 3]})
        self.assertEqual(pl.deux_annees_consecutives(df), (2023, 2024))


class IndicateursTests(SimpleTestCase):
    def test_ratios_et_choix_de_la_base(self):
        irve = pd.DataFrame({"departement": ["75"] * 4 + ["93"] * 2, "identifiant_pdc": list("ABCDEF"),
                             "date_mise_en_service": pd.to_datetime(["2024-01-01", "2024-05-01", "2025-05-01",
                                                                     None, "2024-01-01", "2025-02-01"])})
        parc = pd.DataFrame({"departement": ["75", "75", "93", "93"], "annee": [2025, 2026, 2025, 2026],
                             "vehicules_electriques": [100, 200, 50, 50]})
        ind, info = pl.calculer_indicateurs(irve, parc, 2025, 2026, population=pd.Series({"75": 1000}),
                                            surface_km2=pd.Series({"75": 50.0}))
        r = ind.set_index("departement")
        self.assertEqual(r.loc["75", "points_charge"], 4)
        self.assertEqual(r.loc["75", "points_charge_ref"], 3)  # mis en service avant le 01/01/2026
        self.assertEqual(r.loc["75", "evolution_points_pct"], 50)  # 3 points contre 2 au 01/01/2025
        self.assertEqual(r.loc["75", "evolution_ve_pct"], 100)
        self.assertFalse(info["ratio_dates_alignees"])  # 1 point sur 6 sans date > 10 %
        self.assertEqual(r.loc["75", "points_pour_100_ve"], 2)  # 4 / 200 × 100 (instantané)
        self.assertEqual(r.loc["75", "points_pour_10000_hab"], 40)
        self.assertEqual(r.loc["75", "points_par_100_km2"], 8)
        self.assertTrue(np.isnan(r.loc["93", "points_pour_10000_hab"]))  # population absente : pas de 0
        self.assertTrue(np.isnan(r.loc["77", "evolution_ve_pct"]))       # parc absent

    def test_surface_paris_calculee_sur_les_contours(self):
        from src.cartographie import charger_contours
        surfaces = pl.surfaces_departements_km2(charger_contours())
        self.assertAlmostEqual(surfaces["75"], 105, delta=3)
        self.assertAlmostEqual(surfaces["77"], 5915, delta=60)


class FichiersOfficielsTests(SimpleTestCase):
    """Cas rencontrés avec les vrais fichiers (rapport IRVE téléchargé par erreur, en-têtes SDES)."""

    def test_rapport_de_consolidation_refuse_avec_message_clair(self):
        with tempfile.TemporaryDirectory() as d:
            f = ecrire(d, "rapport.csv", [{"dataset_id": 1, "resource_id": 2, "consolidation_status": "ok",
                                           "error_type": "", "estimated_pdc_count": 3}])
            with self.assertRaisesRegex(ValueError, "RAPPORT de consolidation"):
                pl.nettoyer_irve(f)

    def test_entetes_sdes_larges_reconnues(self):
        cols = ["COMMUNE_CODE", "COMMUNE_LIBELLE", "CARBURANT", "CRITAIR", "CLASSE_VEHICULE",
                "PARC_2011", "PARC_AU_01_01_2012", "2013"]
        m = pl.colonnes_parc(cols)
        self.assertEqual(m["type"], "CLASSE_VEHICULE")
        self.assertEqual(sorted(m["annees_larges"].values()), [2011, 2012, 2013])
        self.assertTrue(pl.est_vp(pd.Series(["vp", "Voitures particulières", "vul"])).tolist() == [True, True, False])


class CoordonneesBornesTests(__import__("unittest").TestCase):
    def test_coordonnees_et_puissance(self):
        import pandas as pd
        from src import pipeline as pl
        df = pd.DataFrame({"coordonneesXY": ["[2.35, 48.85]", "[5.0, 43.0]", "bad"],
                           "puissance_nominale": ["22", "150000", "0"]})
        lon, lat = pl.lire_coordonnees(df, {"lon": None, "lat": None, "xy": "coordonneesXY"})
        self.assertAlmostEqual(lon.iloc[0], 2.35)
        self.assertTrue(pd.isna(lon.iloc[1]) and pd.isna(lat.iloc[2]))
        kw = pl.lire_puissance(df["puissance_nominale"])
        self.assertEqual(list(kw.iloc[:2]), [22.0, 150.0])
        self.assertTrue(pd.isna(kw.iloc[2]))
