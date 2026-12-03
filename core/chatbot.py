"""
FactureIA – Assistant financier et comptable expert
Conforme au SYSTEM_PROMPT v2 : domaines elargis, suggestions proactives.
Fonctionne en local (pandas + SQLite), sans API externe.
"""
import re
import json
import urllib.request
import urllib.error
import pandas as pd

OLLAMA_URL   = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "mistral"   # change selon ton modèle installé (llama3, gemma, etc.)

DEVISE  = "XOF"  # défaut Côte d'Ivoire — remplacé dynamiquement par la devise de la facture
TVA_CI  = 0.18
MOIS_FR = {
    "janvier":1,"fevrier":2,"février":2,"mars":3,"avril":4,
    "mai":5,"juin":6,"juillet":7,"aout":8,"août":8,
    "septembre":9,"octobre":10,"novembre":11,"decembre":12,"décembre":12,
}
MOIS_NOM = ["","Janvier","Février","Mars","Avril","Mai","Juin",
            "Juillet","Août","Septembre","Octobre","Novembre","Décembre"]


def _fmt(v: float, devise: str = DEVISE) -> str:
    return f"{v:,.0f} {devise}".replace(",", " ")


def _tip(*suggestions: str) -> str:
    """Formate la ligne de suggestions proactives."""
    items = " | ".join(f"**{s}**" for s in suggestions)
    return f"\n\nVoulez-vous aussi en savoir plus sur : {items} ?"


# ══════════════════════════════════════════════════════════════════════
#  Base de connaissances – réponses statiques enrichies
# ══════════════════════════════════════════════════════════════════════
KB: dict[str, tuple[list[str], str]] = {

    # ── TVA ────────────────────────────────────────────────────────────
    "tva": (
        ["tva", "taxe valeur ajoutée", "taxe sur la valeur"],
        "**La TVA (Taxe sur la Valeur Ajoutée)**\n\n"
        "Impôt indirect collecté par les entreprises pour l'État.\n\n"
        "**En Côte d'Ivoire (CGI art. 339) :**\n"
        "• Taux normal : **18 %**\n"
        "• Taux réduit : 9 % (certains produits alimentaires)\n"
        "• Exonérations : santé, éducation, exportations\n\n"
        "**Formules :**\n"
        "• HT → TTC : `TTC = HT × 1,18`\n"
        "• TTC → HT : `HT = TTC ÷ 1,18`\n"
        "• TVA = TTC − HT\n\n"
        "Exemple : 500 000 FCFA HT → TVA 90 000 → **TTC 590 000 FCFA**"
        + _tip("déclaration TVA mensuelle", "TVA déductible vs collectée", "régime réel simplifié")
    ),

    # ── HT / TTC ───────────────────────────────────────────────────────
    "ht_ttc": (
        ["ht", "ttc", "hors taxe", "toutes taxes", "hors tva"],
        "**HT vs TTC**\n\n"
        "• **HT** (Hors Taxes) : montant avant TVA — base comptable\n"
        "• **TTC** (Toutes Taxes Comprises) : montant réellement payé\n"
        "• **TVA** = TTC − HT\n\n"
        "En Côte d'Ivoire, taux standard **18 %**.\n\n"
        "| Montant HT | TVA 18% | Montant TTC |\n"
        "|-----------|---------|-------------|\n"
        "| 100 000   | 18 000  | 118 000     |\n"
        "| 500 000   | 90 000  | 590 000     |\n"
        "| 1 000 000 | 180 000 | 1 180 000   |"
        + _tip("calcul TVA automatique", "facture conforme", "déduction TVA")
    ),

    # ── SYSCOHADA ──────────────────────────────────────────────────────
    "syscohada": (
        ["syscohada", "ohada", "plan comptable", "pcg"],
        "**SYSCOHADA révisé (2017)**\n\n"
        "Référentiel comptable de 17 pays africains dont la Côte d'Ivoire.\n\n"
        "**Classes de comptes :**\n"
        "• Classe 1 : Capitaux\n"
        "• Classe 2 : Immobilisations\n"
        "• Classe 3 : Stocks\n"
        "• Classe 4 : Tiers (401 Fournisseurs, 411 Clients)\n"
        "• Classe 5 : Trésorerie\n"
        "• Classe 6 : Charges\n"
        "• Classe 7 : Produits\n\n"
        "**États financiers obligatoires :**\n"
        "Bilan · Compte de résultat · TAFIRE · Notes annexes"
        + _tip("journal comptable", "grand livre", "balance des comptes")
    ),

    # ── Bilan ──────────────────────────────────────────────────────────
    "bilan": (
        ["bilan", "actif", "passif", "patrimoine"],
        "**Le Bilan comptable**\n\n"
        "Photo du patrimoine de l'entreprise à une date donnée.\n\n"
        "**ACTIF** (ce que l'entreprise possède) :\n"
        "• Actif immobilisé : bâtiments, matériel, brevets\n"
        "• Actif circulant : stocks, créances clients, trésorerie\n\n"
        "**PASSIF** (ce que l'entreprise doit) :\n"
        "• Capitaux propres : capital, réserves, résultat\n"
        "• Dettes : emprunts, fournisseurs, fiscales\n\n"
        "**Actif = Passif** (équilibre fondamental)"
        + _tip("compte de résultat", "TAFIRE", "ratios financiers")
    ),

    # ── Compte de résultat ─────────────────────────────────────────────
    "resultat": (
        ["compte de résultat", "compte de resultat", "résultat net", "charges produits"],
        "**Compte de résultat**\n\n"
        "Mesure la performance sur un exercice.\n\n"
        "**Produits** (classe 7) − **Charges** (classe 6) = **Résultat net**\n\n"
        "• Résultat > 0 → **Bénéfice**\n"
        "• Résultat < 0 → **Perte**\n\n"
        "**Soldes intermédiaires de gestion :**\n"
        "• Chiffre d'affaires\n"
        "• Valeur ajoutée\n"
        "• Excédent Brut d'Exploitation (EBE)\n"
        "• Résultat d'exploitation\n"
        "• Résultat net"
        + _tip("EBE et rentabilité", "seuil de rentabilité", "analyse financière")
    ),

    # ── Cash-flow / Trésorerie ─────────────────────────────────────────
    "cashflow": (
        ["cash flow", "cashflow", "trésorerie", "tresorerie", "liquidité", "liquidite", "flux"],
        "**Cash-flow et Trésorerie**\n\n"
        "Le cash-flow mesure les flux réels d'argent entrant et sortant.\n\n"
        "**3 types de flux :**\n"
        "• **Opérationnel** : activité courante (ventes, achats)\n"
        "• **Investissement** : achat/vente d'actifs\n"
        "• **Financement** : emprunts, dividendes, capital\n\n"
        "**Cash-flow libre = EBE − Investissements**\n\n"
        "Un cash-flow positif = entreprise saine.\n"
        "Un cash-flow négatif persistant = risque de cessation de paiement."
        + _tip("plan de trésorerie", "BFR (Besoin en Fonds de Roulement)", "financement court terme")
    ),

    # ── Budget ─────────────────────────────────────────────────────────
    "budget": (
        ["budget", "prévision", "prevision", "planification"],
        "**Gestion budgétaire**\n\n"
        "Le budget est un outil de pilotage prévisionnel.\n\n"
        "**Étapes :**\n"
        "1. Estimer les recettes (CA prévisionnel)\n"
        "2. Lister les charges fixes et variables\n"
        "3. Calculer le résultat prévisionnel\n"
        "4. Comparer réalisé vs prévu (écarts)\n\n"
        "**Règle 50/30/20 (finances personnelles) :**\n"
        "• 50 % besoins essentiels\n"
        "• 30 % loisirs\n"
        "• 20 % épargne"
        + _tip("seuil de rentabilité", "tableau de bord financier", "contrôle de gestion")
    ),

    # ── Investissement / Épargne ───────────────────────────────────────
    "investissement": (
        ["investissement", "investir", "épargne", "epargne", "placement", "rendement", "roi"],
        "**Investissement et Épargne**\n\n"
        "**Principaux placements en Côte d'Ivoire :**\n"
        "• Bons du Trésor (BRVMT) : sécurisés, 5–7 %/an\n"
        "• Actions BRVM (Bourse Régionale) : rendement variable\n"
        "• Immobilier locatif : 6–10 %/an\n"
        "• Assurance-vie : épargne long terme\n"
        "• Microfinance / tontines : rendement élevé, risque élevé\n\n"
        "**ROI (Return on Investment) :**\n"
        "`ROI = (Gain − Coût) ÷ Coût × 100`\n\n"
        "Règle d'or : diversifier pour réduire le risque."
        + _tip("BRVM et marchés financiers", "calcul de rentabilité", "épargne retraite")
    ),

    # ── Devises ────────────────────────────────────────────────────────
    "devises": (
        ["devise", "fcfa", "euro", "dollar", "xof", "taux de change", "conversion"],
        "**Devises et Taux de change**\n\n"
        "**FCFA (XOF)** — Franc CFA Ouest-Africain\n"
        "Utilisé par 8 pays dont la Côte d'Ivoire, arrimé à l'Euro.\n\n"
        "**Parité fixe :**\n"
        "• 1 EUR = **655,957 FCFA** (taux fixe garanti par la France)\n"
        "• 1 USD ≈ 600–620 FCFA (variable)\n\n"
        "**Conversion rapide :**\n"
        "• FCFA → EUR : diviser par 655,957\n"
        "• EUR → FCFA : multiplier par 655,957\n\n"
        "Pour USD, vérifier le taux du jour (BCEAO)."
        + _tip("risque de change", "facturation en devises étrangères", "BCEAO et politique monétaire")
    ),

    # ── Fiscalité CI ───────────────────────────────────────────────────
    "fiscalite": (
        ["impôt", "impot", "fiscalité", "fiscalite", "is", "irpp", "dgi", "déclaration", "declaration"],
        "**Fiscalité en Côte d'Ivoire**\n\n"
        "**Principaux impôts :**\n"
        "• **IS** (Impôt sur les Sociétés) : 25 % du bénéfice net\n"
        "• **IRPP** (Impôt sur le Revenu des Personnes Physiques) : 0–36 %\n"
        "• **TVA** : 18 % (taux normal)\n"
        "• **Patente** : taxe professionnelle annuelle\n"
        "• **IMF** (Impôt Minimum Forfaitaire) : 0,5 % du CA\n\n"
        "**Obligations :**\n"
        "• Déclaration TVA : mensuelle\n"
        "• Déclaration IS : avant le 30 avril\n"
        "• Conservation pièces : **10 ans**\n\n"
        "Pénalités de retard : 5 %/mois."
        + _tip("optimisation fiscale légale", "régime micro-entreprise", "contrôle fiscal DGI")
    ),

    # ── Charges fixes / variables ──────────────────────────────────────
    "charges": (
        ["charge fixe", "charge variable", "charges fixes", "charges variables", "coût fixe"],
        "**Charges fixes vs variables**\n\n"
        "• **Charges fixes** : indépendantes du volume d'activité\n"
        "  Ex : loyer, salaires fixes, assurances, amortissements\n\n"
        "• **Charges variables** : proportionnelles à l'activité\n"
        "  Ex : matières premières, commissions, carburant\n\n"
        "**Seuil de rentabilité :**\n"
        "`CA seuil = Charges fixes ÷ Taux de marge sur coût variable`\n\n"
        "En dessous du seuil → perte. Au-dessus → bénéfice."
        + _tip("calcul du seuil de rentabilité", "marge sur coût variable", "levier opérationnel")
    ),

    # ── Créances / Dettes ──────────────────────────────────────────────
    "creances": (
        ["créance", "creance", "dette", "client", "fournisseur", "recouvrement", "délai de paiement"],
        "**Créances et Dettes**\n\n"
        "• **Créances clients** (compte 411) : argent dû par vos clients\n"
        "• **Dettes fournisseurs** (compte 401) : argent que vous devez\n\n"
        "**Délais légaux en Côte d'Ivoire :**\n"
        "• Délai de paiement standard : **30 jours** après réception\n"
        "• Maximum légal : **60 jours**\n\n"
        "**Indicateurs clés :**\n"
        "• DSO (Days Sales Outstanding) : délai moyen de recouvrement\n"
        "• DPO (Days Payable Outstanding) : délai moyen de paiement\n\n"
        "Un DSO élevé = risque de trésorerie."
        + _tip("relance clients impayés", "escompte de règlement", "affacturage")
    ),

    # ── Anomalies / Fraude ─────────────────────────────────────────────
    "fraude": (
        ["fraude", "anomalie comptable", "faux", "falsification", "détournement"],
        "**Anomalies comptables et Fraude**\n\n"
        "**Signaux d'alerte :**\n"
        "• Factures sans numéro ou numérotation non séquentielle\n"
        "• Montants ronds suspects (ex : 1 000 000 FCFA exactement)\n"
        "• Fournisseur inconnu ou adresse manquante\n"
        "• TVA incorrecte ou absente\n"
        "• Doublons de factures\n\n"
        "**Prévention :**\n"
        "• Séparation des tâches (qui commande ≠ qui paie)\n"
        "• Validation à deux niveaux\n"
        "• Audit interne régulier\n"
        "• Archivage sécurisé des pièces"
        + _tip("audit comptable", "contrôle interne", "procédures de validation")
    ),

    # ── Business Plan ──────────────────────────────────────────────────
    "business_plan": (
        ["business plan", "plan d'affaires", "plan affaires", "création entreprise", "startup"],
        "**Business Plan**\n\n"
        "Document stratégique pour lancer ou développer une activité.\n\n"
        "**Structure type :**\n"
        "1. Résumé exécutif\n"
        "2. Présentation du projet\n"
        "3. Étude de marché\n"
        "4. Stratégie commerciale\n"
        "5. **Plan financier** :\n"
        "   • Compte de résultat prévisionnel (3 ans)\n"
        "   • Plan de trésorerie\n"
        "   • Bilan prévisionnel\n"
        "   • Seuil de rentabilité\n"
        "6. Besoins de financement\n\n"
        "En Côte d'Ivoire : CEPICI pour la création d'entreprise (24h)."
        + _tip("financement bancaire", "investisseurs et levée de fonds", "statuts juridiques SARL/SA")
    ),

    # ── Amortissement ──────────────────────────────────────────────────
    "amortissement": (
        ["amortissement", "amortir", "immobilisation", "dépréciation", "depreciation"],
        "**Amortissements**\n\n"
        "Constatation comptable de la perte de valeur d'un actif dans le temps.\n\n"
        "**Méthodes :**\n"
        "• **Linéaire** : annuité constante = Valeur ÷ Durée\n"
        "• **Dégressif** : annuités décroissantes (accéléré)\n\n"
        "**Durées usuelles (CI) :**\n"
        "• Matériel informatique : 3 ans\n"
        "• Véhicules : 4–5 ans\n"
        "• Mobilier : 10 ans\n"
        "• Bâtiments : 20–50 ans\n\n"
        "Exemple linéaire : Ordinateur 600 000 FCFA sur 3 ans\n"
        "→ Dotation annuelle = **200 000 FCFA/an**"
        + _tip("plan d'amortissement", "valeur nette comptable", "cession d'immobilisation")
    ),
}


# ══════════════════════════════════════════════════════════════════════
#  Chatbot principal
# ══════════════════════════════════════════════════════════════════════
class InvoiceChatbot:
    """
    FactureIA – Assistant financier et comptable expert.
    Conforme au SYSTEM_PROMPT v2.
    """

    def __init__(self, df: pd.DataFrame, username: str = ""):
        self.username = username or "Louis"
        self.df = self._prepare(df)
        self._last_question = ""
        # Devise dominante dans les données (pour les calculs mono-devise)
        if not self.df.empty and "devise" in self.df.columns:
            devises = self.df["devise"].dropna().value_counts()
            self._devise = devises.index[0] if len(devises) > 0 else DEVISE
            self._multi_devise = len(devises) > 1
        else:
            self._devise = DEVISE
            self._multi_devise = False

    # ──────────────────────────────────────────────────────────────────
    #  Helpers multi-devises
    # ──────────────────────────────────────────────────────────────────
    def _totaux_par_devise(self, df: pd.DataFrame) -> dict:
        """
        Calcule HT, TVA, TTC par devise.
        Retourne : {devise: {ht, tva, ttc, nb}}
        Ne mélange JAMAIS les devises.
        """
        if df.empty:
            return {}
        result = {}
        col_dev = "devise" if "devise" in df.columns else None
        for _, row in df.iterrows():
            dev = str(row.get("devise") or "XOF") if col_dev else "XOF"
            if dev not in result:
                result[dev] = {"ht": 0.0, "tva": 0.0, "ttc": 0.0, "nb": 0}
            result[dev]["ht"]  += float(row.get("montant_ht",  0) or 0)
            result[dev]["tva"] += float(row.get("montant_tva", 0) or 0)
            result[dev]["ttc"] += float(row.get("montant_ttc", 0) or 0)
            result[dev]["nb"]  += 1
        return result

    def _fmt_totaux(self, totaux: dict, label_ttc: str = "Total TTC") -> str:
        """Formate les totaux par devise en texte lisible."""
        if not totaux:
            return "Aucune donnée."
        lines = []
        for dev, t in sorted(totaux.items()):
            lines.append(
                f"  **[{dev}]** {t['nb']} facture(s)\n"
                f"  • HT  : {_fmt(t['ht'],  dev)}\n"
                f"  • TVA : {_fmt(t['tva'], dev)}\n"
                f"  • {label_ttc} : **{_fmt(t['ttc'], dev)}**"
            )
        return "\n\n".join(lines)

    def _devise_question(self, q: str) -> str | None:
        """Détecte si la question mentionne une devise spécifique."""
        devises_map = {
            "euro": "EUR", "eur": "EUR", "€": "EUR",
            "dollar": "USD", "usd": "USD", "$": "USD",
            "livre": "GBP", "gbp": "GBP", "£": "GBP",
            "fcfa": "XOF", "xof": "XOF", "franc": "XOF", "cfa": "XOF",
        }
        for kw, dev in devises_map.items():
            if kw in q:
                return dev
        return None

    # ──────────────────────────────────────────────────────────────────
    def _prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame()
        df = df.copy()
        if "fournisseur_nom" in df.columns and "fournisseur" not in df.columns:
            df["fournisseur"] = df["fournisseur_nom"]
        if "date_facture" in df.columns and "date" not in df.columns:
            df["date"] = df["date_facture"]
        for col in ("montant_ttc", "montant_ht", "montant_tva", "tva_taux"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
        if "date" in df.columns:
            df["date_parsed"] = pd.to_datetime(df["date"], errors="coerce")
        return df

    # ──────────────────────────────────────────────────────────────────
    #  Point d'entrée
    # ──────────────────────────────────────────────────────────────────
    def answer(self, question: str) -> str:
        q  = question.strip()
        ql = q.lower()
        self._last_question = q

        # 1. Salutation simple → réponse courte et naturelle
        if self._is_greeting(ql):
            return self._reply_greeting(ql)

        # 2. "Comment vas-tu ?"
        if self._is_how_are_you(ql):
            return (
                f"Je vais très bien, merci !\n\n"
                f"Je suis **FactureIA**, prêt à analyser vos factures et répondre "
                f"à vos questions financières.\n\n"
                f"Comment puis-je vous aider ?"
            )

        # 3. "Qui es-tu ?"
        if self._is_who_are_you(ql):
            return (
                f"Je suis **FactureIA**, votre assistant financier et comptable.\n\n"
                f"Je peux vous aider sur :\n"
                f"• Analyse de vos factures et dépenses\n"
                f"• TVA, fiscalité, impôts (Côte d'Ivoire)\n"
                f"• Investissements, épargne, budget\n"
                f"• Conversions de devises (XOF, EUR, USD)\n"
                f"• Comptabilité SYSCOHADA\n\n"
                f"Que souhaitez-vous explorer ?"
            )

        # 4. Remerciements
        if self._is_thanks(ql):
            return (
                "Avec plaisir ! N'hésitez pas si vous avez d'autres questions.\n\n"
                "Je suis là pour vous aider."
            )

        # 5. Au revoir
        if self._is_goodbye(ql):
            return (
                f"Au revoir **{self.username}** !\n\n"
                f"À bientôt. N'hésitez pas à revenir si vous avez besoin d'aide."
            )

        # 6. Calcul à la volée
        calc = self._try_calc(ql)
        if calc:
            return calc

        # 7. Données réelles (factures) — PRIORITÉ sur la KB
        data_resp = self._answer_data(ql)
        if data_resp:
            return data_resp

        # 8. Hors-sujet
        if self._is_off_topic(ql):
            return (
                "Je suis **FactureIA**, spécialisé en finance et comptabilité. "
                "Je ne peux pas répondre à cette question, mais je peux vous aider sur :\n\n"
                "• Vos factures et dépenses\n"
                "• TVA, impôts, fiscalité CI\n"
                "• Investissements et épargne\n"
                "• Devises et taux de change"
                + _tip("analyse de vos factures", "fiscalité Côte d'Ivoire", "gestion de trésorerie")
            )

        # 9. Base de connaissances
        kb = self._search_kb(ql)
        if kb:
            return kb

        # 10. Fallback (Ollama si disponible)
        return self._fallback()

    def _reply_greeting(self, q: str) -> str:
        """Réponse naturelle et courte à une salutation."""
        import random
        from datetime import datetime

        heure = datetime.now().hour
        if heure < 12:
            moment = "Bonjour"
        elif heure < 18:
            moment = "Bon après-midi"
        else:
            moment = "Bonsoir"

        # Réponses variées selon la salutation
        if any(w in q for w in ["bonsoir","good evening","bonne soirée"]):
            moment = "Bonsoir"
        elif any(w in q for w in ["salut","coucou","hey","wesh","cc"]):
            moment = "Salut"

        nb = len(self.df)
        reponses = [
            f"{moment} **{self.username}** ! Comment puis-je vous aider aujourd'hui ?",
            f"{moment} **{self.username}** ! Que puis-je faire pour vous ?",
            f"{moment} **{self.username}** ! Je suis à votre disposition. Quelle est votre question ?",
        ]
        base = random.choice(reponses)

        if nb > 0:
            base += f"\n\nVous avez **{nb}** facture(s)"

        return base

    # ──────────────────────────────────────────────────────────────────
    #  Détection
    # ──────────────────────────────────────────────────────────────────
    def _is_greeting(self, q: str) -> bool:
        greetings = [
            "bonjour","bonsoir","salut","hello","hi","coucou","hey",
            "bonne journée","yo","good morning","good evening","salam",
            "bjr","bsr","cc","wesh","ça va","ca va","comment vas","comment allez"
        ]
        return any(q.startswith(g) or q == g for g in greetings)

    def _is_thanks(self, q: str) -> bool:
        # Vérifie que c'est vraiment un remerciement et pas une question
        if any(w in q for w in ["combien","comment","pourquoi","quand","quel","que","quoi","est-ce","savoir","veux","voulez","pouvez","peux"]):
            return False
        return any(w in q for w in [
            "merci","thank","thanks","super merci","parfait merci",
            "bravo","génial","genial","nickel","impeccable",
            "c'est bon","c est bon","ok merci","très bien merci",
            "bien reçu","bonne journée merci"
        ])

    def _is_how_are_you(self, q: str) -> bool:
        return any(w in q for w in [
            "comment vas","comment allez","ça va","ca va","tu vas bien",
            "vous allez bien","comment tu","comment vous"
        ])

    def _is_who_are_you(self, q: str) -> bool:
        return any(w in q for w in [
            "qui es-tu","qui êtes","qui etes","qui es tu","c'est quoi",
            "c est quoi","tu es quoi","vous êtes","vous etes","présente-toi",
            "presente-toi","présentation","presentation"
        ])

    def _is_goodbye(self, q: str) -> bool:
        return any(w in q for w in [
            "au revoir","aurevoir","bye","goodbye","à bientôt","a bientot",
            "bonne nuit","bonne soirée","bonne soiree","ciao","tchao"
        ])

    def _is_off_topic(self, q: str) -> bool:
        off = [
            "météo","sport","foot","football","basket","tennis","politique",
            "recette","cuisine","film","cinéma","musique","chanson","jeu","blague",
            "géographie","médecine","santé","maladie","amour","mariage","religion",
            "horoscope","voyage","mode","vêtement","histoire","culture","animal",
            "nature","actualité","news","people","célébrité","technologie",
            "informatique","programmation","code python","intelligence artificielle",
            "chatgpt","science","physique","chimie","biologie"
        ]
        return any(w in q for w in off)

    # ──────────────────────────────────────────────────────────────────
    #  Calcul à la volée
    # ──────────────────────────────────────────────────────────────────
    def _try_calc(self, q: str) -> str | None:
        # Conversion TTC → HT
        m = re.search(r"([\d\s]+)\s*(?:fcfa|f cfa|xof)?\s*ttc", q)
        if m and ("ht" in q or "hors" in q or "convert" in q or "calcul" in q):
            try:
                ttc = float(m.group(1).replace(" ", ""))
                ht  = round(ttc / (1 + TVA_CI), 0)
                tva = round(ttc - ht, 0)
                return (
                    f"**Conversion TTC → HT (TVA 18%)**\n\n"
                    f"• TTC : {_fmt(ttc)}\n"
                    f"• HT  : **{_fmt(ht)}**\n"
                    f"• TVA : {_fmt(tva)}"
                    + _tip("TVA déductible", "facture conforme", "déclaration TVA")
                )
            except Exception:
                pass

        # Conversion HT → TTC
        m = re.search(r"([\d\s]+)\s*(?:fcfa|f cfa|xof)?\s*ht", q)
        if m and ("ttc" in q or "convert" in q or "calcul" in q):
            try:
                ht  = float(m.group(1).replace(" ", ""))
                tva = round(ht * TVA_CI, 0)
                ttc = round(ht + tva, 0)
                return (
                    f"**Conversion HT → TTC (TVA 18%)**\n\n"
                    f"• HT  : {_fmt(ht)}\n"
                    f"• TVA : {_fmt(tva)}\n"
                    f"• TTC : **{_fmt(ttc)}**"
                    + _tip("TVA collectée", "facture conforme", "déclaration TVA")
                )
            except Exception:
                pass

        # Conversion EUR → FCFA
        m = re.search(r"([\d\s,\.]+)\s*(?:euro|eur|€)", q)
        if m and ("fcfa" in q or "convert" in q or "combien" in q):
            try:
                eur  = float(m.group(1).replace(" ", "").replace(",", "."))
                fcfa = round(eur * 655.957, 0)
                return (
                    f"**Conversion EUR → FCFA**\n\n"
                    f"• {eur:,.2f} EUR = **{_fmt(fcfa)}**\n"
                    f"_(Parité fixe : 1 EUR = 655,957 FCFA)_"
                    + _tip("risque de change", "facturation en devises", "BCEAO")
                )
            except Exception:
                pass

        # Conversion FCFA → EUR
        m = re.search(r"([\d\s]+)\s*(?:fcfa|f cfa|xof)", q)
        if m and ("euro" in q or "eur" in q or "€" in q or "convert" in q):
            try:
                fcfa = float(m.group(1).replace(" ", ""))
                eur  = round(fcfa / 655.957, 2)
                return (
                    f"**Conversion FCFA → EUR**\n\n"
                    f"• {_fmt(fcfa)} = **{eur:,.2f} EUR**\n"
                    f"_(Parité fixe : 655,957 FCFA = 1 EUR)_"
                    + _tip("risque de change", "facturation internationale", "BCEAO")
                )
            except Exception:
                pass

        return None

    # ──────────────────────────────────────────────────────────────────
    #  Recherche dans la base de connaissances
    # ──────────────────────────────────────────────────────────────────
    def _search_kb(self, q: str) -> str | None:
        for key, (keywords, response) in KB.items():
            if any(kw in q for kw in keywords):
                return response
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Analyse des données réelles
    # ──────────────────────────────────────────────────────────────────
    def _answer_data(self, q: str) -> str | None:

        # ── Boutons sidebar (textes exacts) ───────────────────────────
        _btn_map = {
            "dépenses ce mois":      lambda: self._spending("ce mois"),
            "total cette année":     lambda: self._spending("cette année"),
            "anomalies détectées":   lambda: self._anomalies(q),
            "fournisseur principal": lambda: self._top_supplier(),
            "résumé global":         lambda: self._summary(),
            "1er trimestre":         lambda: self._quarter("1er trimestre"),
            "total ttc global":      lambda: self._spending("tout"),
        }
        for btn_label, fn in _btn_map.items():
            if q == btn_label:
                return fn()

        # Résumé / synthèse
        if any(w in q for w in ["résumé","resume","global","synthèse","synthese","aperçu","bilan","récapitulatif","recapitulatif"]):
            return self._summary()

        # Anomalies
        if any(w in q for w in ["anomalie","anomalies","problème","probleme","erreur","doublon","suspect"]):
            return self._anomalies(q)

        # Fournisseur principal
        if "fournisseur" in q and any(w in q for w in ["principal","plus","grand","top","premier","meilleur","important"]):
            return self._top_supplier()

        # Liste des fournisseurs
        if any(w in q for w in ["liste","tous","quels","noms","fournisseurs","qui sont","qui sont mes"]) and "fournisseur" in q:
            return self._list_suppliers()

        # Nombre de factures — formulations naturelles élargies
        if re.search(
            r"combien.*facture|nombre.*facture|facture.*combien|"
            r"j[e']?\s*veux\s*savoir.*facture|avons.nous.*facture|"
            r"facture.*avons|facture.*avez|avez.*facture|"
            r"nb.*facture|total.*facture|facture.*total|"
            r"mes factures|vos factures|nos factures",
            q
        ):
            nb = len(self.df)
            if nb == 0:
                return "Vous n'avez aucune facture enregistrée pour le moment." + _tip("importer des factures")
            totaux = self._totaux_par_devise(self.df)
            devises_str = " · ".join(f"{t['nb']} en {dev}" for dev, t in sorted(totaux.items()))
            return (
                f"Vous avez **{nb}** facture(s) enregistrée(s).\n\n"
                f"Répartition : {devises_str}"
                + _tip("résumé global", "fournisseur principal", "anomalies détectées")
            )

        # Dépenses / total — formulations élargies
        if any(w in q for w in [
            "dépens","depens","total","montant","combien","dépensé","depensé",
            "année","annee","mois","semaine","trimestre","période","periode",
            "je veux savoir","savoir combien","quel est le total","quel montant",
            "coût","cout","budget","dépense","depense"
        ]):
            return self._spending(q)

        # Trimestre
        if "trimestre" in q or re.search(r"\bq[1-4]\b", q):
            return self._quarter(q)

        # Comparaison / évolution
        if any(w in q for w in ["compar","évolution","evolution","tendance","progression","augment","diminut"]):
            return self._compare(q)

        # Suggestions / aide
        if any(w in q for w in ["aide","help","quoi","que peux","que peut","propose","peux-tu","pouvez-vous","qu'est-ce"]):
            return self._suggestions()

        # Si données disponibles et question vague → résumé
        if not self.df.empty and any(w in q for w in ["facture","dépense","fournisseur","dépensé","mes données","mon compte"]):
            return self._summary()

        return None

    # ──────────────────────────────────────────────────────────────────
    #  Réponses données
    # ──────────────────────────────────────────────────────────────────
    def _welcome(self) -> str:
        nb  = len(self.df)
        ttc = self.df["montant_ttc"].sum() if not self.df.empty and "montant_ttc" in self.df.columns else 0
        msg = (
            f"Bonjour **{self.username}** ! Je suis **FactureIA**, votre assistant "
            f"financier et comptable expert.\n\n"
            f"Je peux vous aider sur :\n"
            f"• Analyse de vos factures et dépenses\n"
            f"• TVA, fiscalité, impôts (Côte d'Ivoire)\n"
            f"• Investissements, épargne, budget\n"
            f"• Conversions de devises (FCFA, EUR, USD)\n"
            f"• Trésorerie, cash-flow, créances\n"
            f"• Comptabilité générale (SYSCOHADA)\n\n"
        )
        if nb > 0:
            msg += f"**{nb} facture(s)** enregistrée(s) — Total TTC : **{_fmt(ttc, self._devise)}**\n\n"
        msg += "Que souhaitez-vous explorer ?"
        msg += _tip("dépenses du mois", "anomalies détectées", "TVA et fiscalité CI")
        return msg

    def _summary(self) -> str:
        if self.df.empty:
            return (
                "Aucune facture importée pour le moment.\n"
                "Rendez-vous dans l'onglet **Factures** pour importer vos documents."
                + _tip("comment importer une facture", "formats supportés", "extraction automatique")
            )
        nb = len(self.df)
        nb_anom = 0
        if "anomalies" in self.df.columns:
            nb_anom = self.df["anomalies"].apply(
                lambda x: bool(x and str(x).strip() not in ["[]","","None"])
            ).sum()

        # Totaux STRICTS par devise — jamais mélangés
        totaux = self._totaux_par_devise(self.df)

        lines = [f"**Résumé global — {nb} facture(s)** · {nb_anom} anomalie(s)\n"]

        for dev, t in sorted(totaux.items()):
            lines.append(f"**[{dev}]** — {t['nb']} facture(s)")
            lines.append(f"  • HT  : {_fmt(t['ht'],  dev)}")
            lines.append(f"  • TTC : **{_fmt(t['ttc'], dev)}**")

        if "fournisseur" in self.df.columns and "devise" in self.df.columns:
            lines.append("\n**Top fournisseurs par devise :**")
            for dev in sorted(totaux.keys()):
                df_dev = self.df[self.df["devise"] == dev]
                by_sup = (df_dev.groupby("fournisseur")["montant_ttc"]
                          .sum().sort_values(ascending=False).head(3))
                if not by_sup.empty:
                    lines.append(f"  **{dev}** :")
                    ttc_dev = totaux[dev]["ttc"]
                    for name, val in by_sup.items():
                        pct = val / ttc_dev * 100 if ttc_dev > 0 else 0
                        lines.append(f"    – {name} : {_fmt(val, dev)} ({pct:.1f}%)")

        return "\n".join(lines) + _tip("anomalies détectées", "évolution mensuelle", "rapport PDF")

    def _spending(self, q: str) -> str:
        if self.df.empty:
            return "Aucune facture disponible." + _tip("importer des factures", "résumé global")

        period_df, period_label = self._filter_period(q)
        supplier  = self._extract_supplier(q)
        dev_filtre = self._devise_question(q)   # devise mentionnée dans la question

        # Filtre par devise si mentionnée
        if dev_filtre and "devise" in period_df.columns:
            period_df = period_df[period_df["devise"] == dev_filtre]
            if period_df.empty:
                return (
                    f"Aucune facture en **{dev_filtre}** sur {period_label}."
                    + _tip("résumé global", "liste des fournisseurs")
                )

        if supplier:
            mask = period_df["fournisseur"].str.contains(supplier, case=False, na=False)
            sub  = period_df[mask]
            if sub.empty:
                return (
                    f"Aucune facture pour « {supplier} » sur {period_label}."
                    + _tip("liste des fournisseurs", "résumé global")
                )
            totaux = self._totaux_par_devise(sub)
            lines  = [f"**{supplier.title()}** — {period_label} · {len(sub)} facture(s)\n"]
            lines.append(self._fmt_totaux(totaux))
            return "\n".join(lines) + _tip("fournisseur principal", "anomalies fournisseur", "comparaison mensuelle")

        # Totaux par devise — jamais mélangés
        totaux = self._totaux_par_devise(period_df)
        lines  = [f"**Dépenses totales** — {period_label} · {len(period_df)} facture(s)\n"]
        lines.append(self._fmt_totaux(totaux))
        return "\n".join(lines) + _tip("fournisseur principal", "anomalies détectées", "rapport mensuel")

    def _anomalies(self, q: str) -> str:
        if self.df.empty or "anomalies" not in self.df.columns:
            return "Aucune anomalie enregistrée." + _tip("importer des factures", "résumé global")

        period_df, period_label = self._filter_period(q)
        anom = period_df[
            period_df["anomalies"].notna() &
            (~period_df["anomalies"].astype(str).str.strip().isin(["","[]","None"]))
        ]
        if anom.empty:
            return (
                f"Aucune anomalie détectée sur {period_label}."
                + _tip("résumé global", "fournisseur principal", "rapport PDF")
            )

        lines = [f"**{len(anom)} anomalie(s)** — {period_label}\n"]
        for _, row in anom.head(8).iterrows():
            sup  = row.get("fournisseur", "–")
            date = row.get("date", "–")
            ttc  = float(row.get("montant_ttc", 0) or 0)
            dev  = str(row.get("devise") or self._devise)
            typ  = str(row.get("anomalies", ""))
            lines.append(f"• **{sup}** ({date}) [{dev}] — {_fmt(ttc, dev)}")
            lines.append(f"  ↳ {typ}")

        return "\n".join(lines) + _tip("fraude et contrôle interne", "audit comptable", "résumé global")

    def _top_supplier(self) -> str:
        if self.df.empty or "fournisseur" not in self.df.columns:
            return "Aucune donnée fournisseur disponible." + _tip("importer des factures")

        by_sup = (self.df.groupby("fournisseur")["montant_ttc"]
                  .sum().sort_values(ascending=False))
    def _top_supplier(self) -> str:
        if self.df.empty or "fournisseur" not in self.df.columns:
            return "Aucune donnée fournisseur disponible." + _tip("importer des factures")

        if "devise" in self.df.columns and self._multi_devise:
            # Multi-devises : top fournisseur par devise
            lines = ["**Fournisseur principal par devise :**\n"]
            for dev in sorted(self.df["devise"].dropna().unique()):
                df_dev = self.df[self.df["devise"] == dev]
                if df_dev.empty:
                    continue
                by_sup = df_dev.groupby("fournisseur")["montant_ttc"].sum().sort_values(ascending=False)
                if by_sup.empty:
                    continue
                top = by_sup.index[0]
                val = by_sup.iloc[0]
                ttc_dev = df_dev["montant_ttc"].sum()
                pct = val / ttc_dev * 100 if ttc_dev > 0 else 0
                nb  = len(df_dev[df_dev["fournisseur"] == top])
                lines.append(
                    f"  **[{dev}]** → {top}\n"
                    f"    {_fmt(val, dev)} ({pct:.1f}%) · {nb} facture(s)"
                )
            return "\n".join(lines) + _tip("liste des fournisseurs", "dépenses par fournisseur")
        else:
            by_sup = (self.df.groupby("fournisseur")["montant_ttc"]
                      .sum().sort_values(ascending=False))
            top = by_sup.index[0]
            val = by_sup.iloc[0]
            ttc = self.df["montant_ttc"].sum()
            pct = val / ttc * 100 if ttc > 0 else 0
            nb  = len(self.df[self.df["fournisseur"] == top])
            return (
                f"**Fournisseur principal : {top}**\n\n"
                f"• Montant TTC : {_fmt(val, self._devise)}\n"
                f"• Part du total : {pct:.1f} %\n"
                f"• Factures : {nb}"
                + _tip("négociation fournisseur", "délais de paiement", "créances et dettes")
            )

    def _list_suppliers(self) -> str:
        if self.df.empty or "fournisseur" not in self.df.columns:
            return "Aucune donnée fournisseur disponible." + _tip("importer des factures")

        if "devise" in self.df.columns and self._multi_devise:
            # Groupé par devise
            lines = [f"**Fournisseurs par devise :**\n"]
            for dev in sorted(self.df["devise"].dropna().unique()):
                df_dev = self.df[self.df["devise"] == dev]
                by_sup = df_dev.groupby("fournisseur")["montant_ttc"].sum().sort_values(ascending=False)
                ttc_dev = df_dev["montant_ttc"].sum()
                lines.append(f"**[{dev}]** — {len(by_sup)} fournisseur(s)")
                for i, (name, val) in enumerate(by_sup.items(), 1):
                    nb  = len(df_dev[df_dev["fournisseur"] == name])
                    pct = val / ttc_dev * 100 if ttc_dev > 0 else 0
                    lines.append(f"  {i}. {name} — {_fmt(val, dev)} ({pct:.1f}%) · {nb} facture(s)")
            return "\n".join(lines) + _tip("fournisseur principal", "dépenses par fournisseur")
        else:
            ttc_total = self.df["montant_ttc"].sum()
            by_sup = (self.df.groupby("fournisseur")["montant_ttc"]
                      .sum().sort_values(ascending=False))
            lines = [f"**{len(by_sup)} fournisseur(s) :**\n"]
            for i, (name, val) in enumerate(by_sup.items(), 1):
                nb  = len(self.df[self.df["fournisseur"] == name])
                pct = val / ttc_total * 100 if ttc_total > 0 else 0
                lines.append(f"{i}. **{name}** — {_fmt(val, self._devise)} ({pct:.1f}%) · {nb} facture(s)")
            return "\n".join(lines) + _tip("fournisseur principal", "dépenses par fournisseur")

    def _quarter(self, q: str) -> str:
        if self.df.empty or "date_parsed" not in self.df.columns:
            return "Dates non disponibles." + _tip("importer des factures")

        now = pd.Timestamp.now()
        if "1er" in q or "premier" in q or "q1" in q:
            s, e, lbl = pd.Timestamp(now.year,1,1), pd.Timestamp(now.year,3,31), f"1er trimestre {now.year}"
        elif "2" in q and "trimestre" in q or "q2" in q:
            s, e, lbl = pd.Timestamp(now.year,4,1), pd.Timestamp(now.year,6,30), f"2e trimestre {now.year}"
        elif "3" in q and "trimestre" in q or "q3" in q:
            s, e, lbl = pd.Timestamp(now.year,7,1), pd.Timestamp(now.year,9,30), f"3e trimestre {now.year}"
        elif "4" in q and "trimestre" in q or "q4" in q:
            s, e, lbl = pd.Timestamp(now.year,10,1), pd.Timestamp(now.year,12,31), f"4e trimestre {now.year}"
        else:
            s = now - pd.DateOffset(months=3)
            e, lbl = now, "dernier trimestre"

        sub = self.df[(self.df["date_parsed"] >= s) & (self.df["date_parsed"] <= e)]
        if sub.empty:
            return f"Aucune facture sur le {lbl}." + _tip("résumé global", "dépenses annuelles")

        ttc = sub["montant_ttc"].sum()
        ht  = sub["montant_ht"].sum() if "montant_ht" in sub.columns else 0
        return (
            f"**{lbl.capitalize()}**\n\n"
            f"• Factures : {len(sub)}\n"
            f"• Base HT  : {_fmt(ht, self._devise)}\n"
            f"• TVA 18 % : {_fmt(round(ht * TVA_CI, 0), self._devise)}\n"
            f"• Total TTC: **{_fmt(ttc, self._devise)}**"
            + _tip("comparaison trimestrielle", "rapport PDF", "anomalies du trimestre")
        )

    def _compare(self, q: str) -> str:
        if self.df.empty or "date_parsed" not in self.df.columns:
            return "Données insuffisantes pour la comparaison." + _tip("importer des factures")

        now    = pd.Timestamp.now()
        m_cur  = now.month
        m_prev = m_cur - 1 if m_cur > 1 else 12
        y_prev = now.year if m_cur > 1 else now.year - 1

        cur  = self.df[self.df["date_parsed"].dt.month == m_cur]
        prev = self.df[(self.df["date_parsed"].dt.month == m_prev) &
                       (self.df["date_parsed"].dt.year  == y_prev)]

        ttc_c = cur["montant_ttc"].sum()
        ttc_p = prev["montant_ttc"].sum()
        delta = ttc_c - ttc_p
        pct   = (delta / ttc_p * 100) if ttc_p > 0 else 0
        arrow = "Hausse." if delta >= 0 else "Baisse."

        return (
            f"**Comparaison mensuelle**\n\n"
            f"• {MOIS_NOM[m_prev]} {y_prev} : {_fmt(ttc_p, self._devise)}\n"
            f"• {MOIS_NOM[m_cur]} {now.year}  : {_fmt(ttc_c, self._devise)}\n\n"
            f"{arrow} Variation : **{'+' if delta >= 0 else ''}{_fmt(delta, self._devise)}** "
            f"({'+' if pct >= 0 else ''}{pct:.1f} %)"
            + _tip("analyse trimestrielle", "budget prévisionnel", "cash-flow")
        )

    def _suggestions(self) -> str:
        return (
            "**Voici ce que je peux faire pour vous :**\n\n"
            "**Sur vos factures :**\n"
            "• « Résumé global de mes factures »\n"
            "• « Dépenses du mois de mars »\n"
            "• « Anomalies détectées »\n"
            "• « Fournisseur principal »\n\n"
            "**Comptabilité & Finance :**\n"
            "• « C'est quoi la TVA ? »\n"
            "• « Différence HT et TTC »\n"
            "• « Obligations fiscales en Côte d'Ivoire »\n"
            "• « Comment lire un bilan ? »\n\n"
            "**Calculs rapides :**\n"
            "• « 500 000 FCFA TTC en HT »\n"
            "• « 1 000 EUR en FCFA »\n"
            "• « 1er trimestre 2026 »"
            + _tip("cash-flow et trésorerie", "investissements BRVM", "business plan")
        )

    def _ask_ollama(self, question: str) -> str | None:
        """Envoie la question à Ollama uniquement si elle est financière/comptable."""
        # Refuse les sujets hors-sujet même pour Ollama
        off_topic = [
            "météo","sport","foot","football","politique","recette","cuisine",
            "film","musique","jeu","blague","géographie","médecine","santé",
            "amour","religion","horoscope","voyage","mode","histoire","culture",
            "animal","nature","science","technologie","informatique","code",
            "programmation","actualité","news","people","célébrité"
        ]
        ql = question.lower()
        if any(w in ql for w in off_topic):
            return None

        # Vérifie qu'il y a un lien avec la finance/comptabilité
        finance_keywords = [
            "facture","fournisseur","tva","impôt","comptab","finance","budget",
            "dépense","montant","fcfa","euro","dollar","bilan","résultat",
            "trésorerie","cash","charge","produit","amortissement","fiscal",
            "déclaration","syscohada","ohada","créance","dette","investissement",
            "épargne","rendement","roi","salaire","cotisation","audit"
        ]
        if not any(w in ql for w in finance_keywords):
            return None

        system_prompt = (
            "Tu es FactureIA, un assistant financier et comptable expert spécialisé "
            "en Côte d'Ivoire (SYSCOHADA, TVA 18%, fiscalité DGI). "
            "Tu réponds UNIQUEMENT aux questions de finance, comptabilité, fiscalité et gestion. "
            "Pour tout autre sujet, réponds : 'Je suis spécialisé en finance et comptabilité uniquement.' "
            "Réponds en français, de façon concise et professionnelle."
        )
        payload = json.dumps({
            "model": OLLAMA_MODEL,
            "prompt": f"{system_prompt}\n\nQuestion : {question}",
            "stream": False,
        }).encode("utf-8")

        try:
            req = urllib.request.Request(
                OLLAMA_URL,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("response", "").strip() or None
        except urllib.error.URLError:
            return None
        except Exception:
            return None

    def _fallback(self) -> str:
        # Tente Ollama avec contexte DB si question financière
        if not self.df.empty:
            # Prépare un résumé DB pour enrichir le contexte Ollama
            ttc   = self.df["montant_ttc"].sum() if "montant_ttc" in self.df.columns else 0
            nb    = len(self.df)
            fours = ""
            if "fournisseur" in self.df.columns:
                top5 = (self.df.groupby("fournisseur")["montant_ttc"]
                        .sum().sort_values(ascending=False).head(5))
                fours = ", ".join(f"{n} ({v:,.0f} {self._devise})" for n, v in top5.items())

            ctx_question = (
                f"{self._last_question}\n\n"
                f"[Contexte DB : {nb} factures, total TTC {ttc:,.0f} {self._devise}"
                + (f", top fournisseurs : {fours}" if fours else "")
                + "]"
            )
            ollama_resp = self._ask_ollama(ctx_question)
        else:
            ollama_resp = self._ask_ollama(self._last_question)

        if ollama_resp:
            return ollama_resp

        if not self.df.empty:
            ttc = self.df["montant_ttc"].sum() if "montant_ttc" in self.df.columns else 0
            nb  = len(self.df)
            intro = (
                f"Je n'ai pas bien compris votre question.\n\n"
                f"**{nb} facture(s)** — Total TTC : **{_fmt(ttc, self._devise)}**\n\n"
            )
        else:
            intro = "Je n'ai pas bien compris votre question.\n\n"
        return intro + self._suggestions()

    # ──────────────────────────────────────────────────────────────────
    #  Helpers
    # ──────────────────────────────────────────────────────────────────
    def _filter_period(self, q: str) -> tuple:
        if "date_parsed" not in self.df.columns:
            return self.df, "toute la période"

        now = pd.Timestamp.now()

        for nom, num in MOIS_FR.items():
            if nom in q:
                m_year = re.search(r"\b(20\d{2})\b", q)
                year   = int(m_year.group(1)) if m_year else now.year
                sub    = self.df[
                    (self.df["date_parsed"].dt.month == num) &
                    (self.df["date_parsed"].dt.year  == year)
                ]
                return sub, f"{MOIS_NOM[num]} {year}"

        if any(w in q for w in ["ce mois","mois en cours","mois-ci"]):
            sub = self.df[
                (self.df["date_parsed"].dt.month == now.month) &
                (self.df["date_parsed"].dt.year  == now.year)
            ]
            return sub, f"{MOIS_NOM[now.month]} {now.year}"

        if any(w in q for w in ["cette année","cette annee","année en cours"]):
            return self.df[self.df["date_parsed"].dt.year == now.year], f"année {now.year}"

        m_year = re.search(r"\b(20\d{2})\b", q)
        if m_year:
            year = int(m_year.group(1))
            return self.df[self.df["date_parsed"].dt.year == year], f"année {year}"

        return self.df, "toute la période"

    def _extract_supplier(self, q: str) -> str | None:
        for pat in [
            r"chez\s+([\w\s&]+?)(?:\s+en|\s+ce|\s+cette|\s+pour|\s+sur|$)",
            r"pour\s+([\w\s&]+?)(?:\s+en|\s+ce|\s+cette|$)",
        ]:
            m = re.search(pat, q)
            if m:
                val = m.group(1).strip()
                if len(val) > 2 and val not in ("moi","vous","nous","lui","elle"):
                    return val
        return None
