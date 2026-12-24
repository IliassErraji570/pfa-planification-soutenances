"""Identité visuelle commune : palette, typographie, cartes, en-têtes, étapes, barre latérale.

Palette (aussi dans .streamlit/config.toml) : fond #F6F7F9, surfaces blanches, texte #0F172A / #475569,
bleu principal #2563EB, sarcelle #0D9488 pour les validations, orange #D97706 pour les avertissements,
rouge #DC2626 pour les erreurs. Méthodes : CP-SAT en bleu, Contract Net en violet (mêmes couleurs partout).
"""

import streamlit as st

COULEURS = {
    "texte": "#0F172A", "doux": "#475569", "discret": "#94A3B8", "bord": "#E2E8F0", "fond": "#F6F7F9",
    "surface": "#FFFFFF", "bleu": "#2563EB", "bleu_pale": "#EFF4FF", "ok": "#0D9488", "alerte": "#D97706",
    "erreur": "#DC2626", "cpsat": "#2563EB", "contract_net": "#6D28D9",
    # anciens noms (pages conservées)
    "nuit": "#0F172A", "turquoise": "#0D9488",
}

_CSS = f"""
<style>
  .block-container {{ padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1680px; }}
  h1 {{ color: {COULEURS['texte']}; letter-spacing: -0.02em; margin-bottom: 0 !important; }}
  h2, h3 {{ color: {COULEURS['texte']}; letter-spacing: -0.01em; }}
  /* Cartes : conteneurs à bordure, fond blanc, ombre très légère */
  div[data-testid="stVerticalBlockBorderWrapper"] {{ background: {COULEURS['surface']}; border-radius: 10px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); }}
  /* Indicateurs : sobres, sans carte décorative */
  div[data-testid="stMetricLabel"] p {{ color: {COULEURS['doux']}; font-size: 0.8rem; font-weight: 600; }}
  div[data-testid="stMetricValue"] {{ font-size: 1.35rem !important; font-weight: 650; color: {COULEURS['texte']}; }}
  /* Onglets */
  button[data-baseweb="tab"] p {{ font-weight: 600; font-size: 0.95rem; }}
  /* En-tête de page */
  .pfa-titre-zone {{ margin: 0 0 0.9rem 0; }}
  .pfa-surtitre {{ color: {COULEURS['bleu']}; font-size: 0.74rem; font-weight: 700; letter-spacing: 0.1em;
    text-transform: uppercase; margin-bottom: 0.2rem; }}
  .pfa-soustitre {{ color: {COULEURS['doux']}; font-size: 0.98rem; margin: 0.3rem 0 0 0; max-width: 62rem;
    line-height: 1.5; }}
  /* Titre d'étape */
  .pfa-etape {{ display: flex; align-items: baseline; gap: 0.6rem; margin: 0.4rem 0 0.2rem 0; }}
  .pfa-etape .num {{ display: inline-flex; align-items: center; justify-content: center; width: 1.7rem;
    height: 1.7rem; border-radius: 50%; background: {COULEURS['bleu']}; color: #fff; font-weight: 700;
    font-size: 0.9rem; flex: none; }}
  .pfa-etape .tit {{ font-size: 1.2rem; font-weight: 700; color: {COULEURS['texte']}; }}
  .pfa-consigne {{ color: {COULEURS['doux']}; font-size: 0.93rem; margin: 0 0 0.8rem 2.3rem; line-height: 1.5; }}
  .pfa-section {{ color: {COULEURS['texte']}; font-weight: 650; font-size: 1.02rem; margin: 1.1rem 0 0.45rem 0; }}
  .pfa-aide {{ color: {COULEURS['doux']}; font-size: 0.88rem; line-height: 1.5; }}
  /* État vide */
  .pfa-vide {{ border: 1px dashed #CBD5E1; border-radius: 10px; padding: 1.1rem 1.2rem; background: #FBFCFD;
    color: {COULEURS['doux']}; }}
  .pfa-vide b {{ color: {COULEURS['texte']}; }}
  /* Méthodes */
  .pfa-methode {{ font-weight: 700; font-size: 1.05rem; }}
  .pfa-methode.cpsat {{ color: {COULEURS['cpsat']}; }}
  .pfa-methode.contract_net {{ color: {COULEURS['contract_net']}; }}
  .pfa-methode small {{ display: block; color: {COULEURS['doux']}; font-weight: 500; font-size: 0.84rem; }}
  /* Barre latérale claire */
  section[data-testid="stSidebar"] {{ border-right: 1px solid {COULEURS['bord']}; }}
  .pfa-marque {{ padding: 0 0 0.6rem 0; }}
  .pfa-marque .sous {{ color: {COULEURS['doux']}; font-size: 0.8rem; line-height: 1.4; }}
  .pfa-info {{ color: {COULEURS['discret']}; font-size: 0.76rem; line-height: 1.5;
    border-top: 1px solid {COULEURS['bord']}; padding-top: 0.6rem; margin-top: 0.4rem; }}
</style>
"""


def appliquer_theme() -> None:
    st.html(_CSS)
