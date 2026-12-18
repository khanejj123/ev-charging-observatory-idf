import json
from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse

RESULTATS = Path(__file__).resolve().parents[2] / "resultats"
DISPONIBLE = (RESULTATS / "indicateurs_departements_idf.csv").exists()


def selection(reponse):
    data = json.loads(reponse.content.decode().split('id="idf-map-data">')[1].split("</script>")[0])
    return {c for c, r in data["departements"].items() if r["actif"]}, data


class DashboardTests(SimpleTestCase):
    def test_accueil_charge_avec_ou_sans_resultats(self):
        rep = self.client.get(reverse("accueil"))
        self.assertEqual(rep.status_code, 200)
        self.assertIn("Projet IA S1", rep.content.decode("utf-8"))

    def test_parametres_invalides_ne_provoquent_pas_d_erreur_500(self):
        rep = self.client.get("/", {"critere": "indefini", "dep": "00", "n": "-4", "seuil_min": "abc",
                                    "deps": ["99"], "ordre": "x"})
        self.assertEqual(rep.status_code, 200)
        if DISPONIBLE:
            self.assertIn("N doit être un entier strictement positif", rep.content.decode())

    def test_filtres_appliques_a_la_carte_au_tableau_et_a_l_export(self):
        if not DISPONIBLE:
            self.skipTest("Exécuter le notebook 01 au préalable.")
        params = {"deps": ["75", "93", "95"], "critere": "points_pour_100_ve", "n": "1000"}
        rep = self.client.get("/", params)
        actifs, data = selection(rep)
        self.assertEqual(actifs, {"75", "93", "95"})
        self.assertEqual(data["criteres"]["points_pour_100_ve"]["label"], "Points pour 1 000 VE")
        html = rep.content.decode()
        self.assertIn("Filtres avancés", html)
        self.assertNotIn('data-departement="77"', html)
        export = self.client.get(reverse("telecharger_resultats"), params)
        self.assertEqual(export.status_code, 200)
        self.assertTrue(export["Content-Type"].startswith("text/csv"))
        lignes = export.content.decode("utf-8-sig").splitlines()
        self.assertEqual(len(lignes), 4)
        for colonne in ("points_pour_1000_ve", "mode", "parc_sdes_au", "extraction_irve", "sources", "filtres"):
            self.assertIn(colonne, lignes[0])

    def test_changer_n_ne_change_pas_le_classement(self):
        if not DISPONIBLE:
            self.skipTest("Exécuter le notebook 01 au préalable.")
        ordres = []
        for n in ("100", "100000"):
            html = self.client.get("/", {"critere": "points_pour_100_ve", "n": n}).content.decode()
            ordres.append([part.split('"')[0] for part in html.split('<tr data-departement="')[1:]])
        self.assertEqual(ordres[0], ordres[1])

    def test_seuil_minimum(self):
        if not DISPONIBLE:
            self.skipTest("Exécuter le notebook 01 au préalable.")
        tous, _ = selection(self.client.get("/", {"critere": "points_charge"}))
        actifs, _ = selection(self.client.get("/", {"critere": "points_charge", "seuil_min": "1e12"}))
        self.assertEqual(len(tous), 8)
        self.assertEqual(actifs, set())

    def test_mode_demonstration_signale(self):
        statut = json.loads((RESULTATS / "statut_donnees.json").read_text(encoding="utf-8")) if DISPONIBLE else {}
        if statut.get("fictif"):
            self.assertIn("MODE DÉMONSTRATION", self.client.get("/").content.decode())


class BornesJsonTests(__import__("django.test", fromlist=["SimpleTestCase"]).SimpleTestCase):
    def test_bornes_json(self):
        from django.urls import reverse
        r = self.client.get(reverse("bornes_json"))
        self.assertIn(r.status_code, (200, 404))
        if r.status_code == 200:
            import json
            d = json.loads(b"".join(r.streaming_content))
            self.assertEqual(d["colonnes"][:2], ["lat", "lon"])
