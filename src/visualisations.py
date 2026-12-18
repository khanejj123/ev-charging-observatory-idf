"""Visualisations réutilisables dans le notebook et Django (mêmes définitions)."""
from __future__ import annotations
import pandas as pd
import plotly.graph_objects as go

from src.indicateurs import DEPS, DICTIONNAIRE

COORD = {
 "75":(48.8566,2.3522),"77":(48.6050,2.9800),"78":(48.8060,1.8800),
 "91":(48.5300,2.2700),"92":(48.8350,2.2030),"93":(48.9180,2.5000),
 "94":(48.7900,2.4750),"95":(49.0570,2.2000),
}
# (libellé, unité, une valeur faible attire l'attention) : dérivé du dictionnaire unique.
CRITERES = {code: (m["label"], m["unite"], m["priorite_croissant"]) for code, m in DICTIONNAIRE.items()}


def libelle_ratio(n: int) -> str:
    return f"Points pour {n:,} VE".replace(",", "\u202f")


def carte_idf(df: pd.DataFrame, critere: str = "points_charge", *, geojson=None,
              figure_title=None, departement='75', statut=None, actifs=None, n=100, bornes_url=None):
    """Vrai plan routier Leaflet, contours locaux et export HTML autonome."""
    from src.cartographie import CarteIDF
    return CarteIDF(df, critere, geojson=geojson, figure_title=figure_title,
                    departement=departement, statut=statut, actifs=actifs, n=n, bornes_url=bornes_url)


def barres_idf(df: pd.DataFrame, critere: str, unite: str | None = None):
    """Barres dans l'ordre du tableau (déjà trié par la vue) : le 1er en haut."""
    unite = unite or CRITERES[critere][1]
    data = df.copy()
    data[critere] = pd.to_numeric(data[critere],errors="coerce")
    decimales = DICTIONNAIRE[critere]["decimales"]
    data = data.iloc[::-1]
    fig = go.Figure(go.Bar(x=data[critere], y=data["nom"], orientation="h",
        marker_color="#0891b2", text=data[critere].round(decimales), textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>%{x:,.2f} "+unite+"<extra></extra>"))
    fig.update_layout(height=420, margin={"l":15,"r":60,"t":18,"b":24},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family":"Arial","size":12,"color":"#16263b"},
        xaxis={"title":unite,"showgrid":True,"gridcolor":"#e4edea","zeroline":False},
        yaxis={"title":"","showgrid":False})
    return fig


def dispersion_idf(df):
    df = df.copy()
    for c in ("points_charge", "ve_recent", "evolution_ve_pct"):
        df[c] = pd.to_numeric(df[c],errors="coerce")
    fig=go.Figure(go.Scatter(x=df["ve_recent"],y=df["points_charge"],cliponaxis=False,mode="markers+text",
        text=df["departement"],textposition="top center",
        marker={"size":df["evolution_ve_pct"].fillna(0).clip(lower=0)*0.5+17,
                "color":df["evolution_ve_pct"], "colorscale":"YlGnBu",
                "showscale":True,"colorbar":{"title":"Croissance %","thickness":13}},
        customdata=df["nom"],hovertemplate="%{customdata}<br>VE : %{x:,.0f}<br>Points : %{y:,.0f}<extra></extra>"))
    fig.update_layout(height=430, margin={"l":12,"r":15,"t":15,"b":40},
        font={"family":"Arial","color":"#16263b"},paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",xaxis_title="Parc de VP électriques",yaxis_title="Points de charge publics",
        xaxis={"showgrid":True,"gridcolor":"#e8ecef"},yaxis={"showgrid":True,"gridcolor":"#e8ecef"})
    return fig
