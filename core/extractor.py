"""
Extraction stricte des factures – FactureIA Desktop
Règles absolues :
  1. Ne calcule RIEN, ne déduit RIEN, n'invente RIEN depuis le texte.
  2. Copie uniquement les montants VISIBLES sur la facture.
  3. Si un champ est absent → NULL (jamais 0 à la place d'une absence).
  4. Pas de TVA → tva=0, tauxTVA=0, aTVA=false.
  5. Devise exacte du document, sans conversion.
  6. Calcul comptable ivoirien : TVA 18% standard (CGI art. 339).
     Exonérations reconnues : santé, éducation, exportations, produits de 1ère nécessité.
"""
import re
import os
from typing import Any

# ── Taux TVA Côte d'Ivoire (CGI) ─────────────────────────────────────
TVA_CI_STD   = 0.18   # taux normal
TVA_CI_REDUIT = 0.09  # taux réduit (certains produits alimentaires)

# ── Performance ───────────────────────────────────────────────────────
MAX_PDF_PAGES = 15      # au-delà, ce n'est plus une facture courante

# ── Sécurité : fichiers venant de l'extérieur ─────────────────────────
MAX_FILE_SIZE = 20 * 1024 * 1024        # 20 Mo, comme l'interface web
try:
    from PIL import Image as _PILImage
    _PILImage.MAX_IMAGE_PIXELS = 40_000_000   # refuse les « bombes » d'image
except Exception:
    pass

_SIGNATURES = (b"%PDF-", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


def check_input_file(filepath: str) -> None:
    """Refuse un fichier trop gros ou dont le contenu n'est pas un vrai
    PDF, PNG ou JPEG (quelle que soit son extension)."""
    size = os.path.getsize(filepath)
    if size == 0:
        raise ValueError("Le fichier est vide.")
    if size > MAX_FILE_SIZE:
        raise ValueError("Fichier trop volumineux (20 Mo maximum).")
    with open(filepath, "rb") as f:
        head = f.read(1024)
    # Certains PDF ont quelques octets avant l'en-tête %PDF-
    if not (b"%PDF-" in head or head.startswith(_SIGNATURES[1:])):
        raise ValueError("Format non reconnu : seuls les PDF, PNG et JPEG sont acceptés.")
OCR_MAX_SIDE  = 2000    # px : taille maximale d'une image avant OCR
OCR_TIMEOUT   = 12      # s : délai maximal de lecture d'une image

_NER_PIPELINE = None


def _load_ner():
    """Charge le modèle NER une seule fois par lancement (facultatif)."""
    global _NER_PIPELINE
    if _NER_PIPELINE is None:
        try:
            from transformers import pipeline
            _NER_PIPELINE = pipeline(
                "ner",
                model="Jean-Baptiste/camembert-ner",
                aggregation_strategy="simple",
            )
        except Exception:
            _NER_PIPELINE = False      # mode dégradé sans NER
    return _NER_PIPELINE or None


# ── Constantes ────────────────────────────────────────────────────────
CATEGORIES = [
    "Télécommunications", "Energie", "Transport", "Restauration",
    "Fournitures", "Services", "Logiciel", "Autre"
]

_CAT_KEYWORDS = {
    "Télécommunications": ["orange", "mtn", "moov", "telecom", "mobile", "internet",
                           "téléphone", "telephone", "réseau", "reseau", "wave"],
    "Energie":            ["électricité", "electricite", "cie", "sodeci", "eau",
                           "énergie", "energie", "carburant", "fuel", "gaz"],
    "Transport":          ["transport", "utb", "taxi", "avion", "air", "voyage",
                           "livraison", "fret", "logistique"],
    "Restauration":       ["restaurant", "repas", "traiteur", "alimentation",
                           "nourriture", "café", "cafe", "hotel"],
    "Fournitures":        ["fourniture", "papier", "bureau", "imprimante",
                           "cartouche", "stylo", "matériel", "materiel"],
    "Logiciel":           ["logiciel", "software", "licence", "abonnement",
                           "saas", "cloud", "microsoft", "adobe", "google"],
    "Services":           ["service", "prestation", "conseil", "consulting",
                           "formation", "audit", "maintenance", "nettoyage"],
}

# Mots-clés d'exonération TVA (CGI Côte d'Ivoire)
_EXONERATION_KEYWORDS = [
    "exonér", "exoner", "hors tva", "sans tva", "non assujetti",
    "non soumis", "exempt", "franchise"
]


# ══════════════════════════════════════════════════════════════════════
#  Extracteur principal
# ══════════════════════════════════════════════════════════════════════
class InvoiceExtractor:
    """
    Extrait les données d'une facture PDF ou image.
    Retourne un dict conforme au schéma JSON strict.
    """

    def __init__(self):
        # Le modèle NER (transformers + torch) prenait 10 à 60 s à charger à
        # chaque analyse, et tentait un téléchargement de ~450 Mo au premier
        # lancement. La détection du fournisseur par règles suffit : le NER
        # n'est chargé que si FACTUREIA_NER=1 est mis dans le fichier .env.
        self.ner = _load_ner() if os.getenv("FACTUREIA_NER", "").strip() == "1" else None
        # Le texte d'un fichier est lu une seule fois (is_invoice puis
        # extract_fields le réutilisent).
        self._text_cache: dict = {}

    # ──────────────────────────────────────────────────────────────────
    #  Extraction du texte brut
    # ──────────────────────────────────────────────────────────────────
    def extract_text(self, filepath: str) -> str:
        try:
            st = os.stat(filepath)
            key = (os.path.abspath(filepath), st.st_mtime, st.st_size)
        except OSError:
            key = None
        if key is not None and key in self._text_cache:
            return self._text_cache[key]
        check_input_file(filepath)
        ext = filepath.lower().split(".")[-1]
        if ext == "pdf":
            text = self._text_from_pdf(filepath)
        else:
            text = self._text_from_image(filepath)
        if key is not None:
            if len(self._text_cache) > 32:
                self._text_cache.clear()
            self._text_cache[key] = text
        return text

    def _text_from_pdf(self, filepath: str) -> str:
        try:
            import pdfplumber
            with pdfplumber.open(filepath) as pdf:
                pages_text = []
                for n, page in enumerate(pdf.pages[:MAX_PDF_PAGES]):
                    # Extrait le texte normal
                    text = page.extract_text() or ""
                    # Le bloc FOURNISSEUR est sur la première page : inutile
                    # d'analyser les mots des pages suivantes.
                    if n > 0:
                        pages_text.append(text)
                        continue
                    # Ajoute une annotation de la colonne gauche pour le fournisseur
                    try:
                        words = page.extract_words()
                        mid = page.width / 2
                        left_words = [w["text"] for w in words if w["x0"] < mid]
                        # Cherche le bloc FOURNISSEUR dans la colonne gauche
                        if "FOURNISSEUR" in left_words or "EMETTEUR" in left_words or "ÉMETTEUR" in left_words:
                            try:
                                idx = next(
                                    i for i, w in enumerate(left_words)
                                    if w.upper() in ("FOURNISSEUR", "EMETTEUR", "ÉMETTEUR")
                                )
                                # Les mots suivants jusqu'au code postal = nom fournisseur
                                supplier_words = []
                                for w in left_words[idx+1:]:
                                    if re.match(r"^\d{5}$", w):  # code postal → stop
                                        break
                                    if w.upper() in ("CLIENT", "CUSTOMER", "ACHETEUR"):
                                        break
                                    # Adresse (numéro + rue) → stop
                                    if re.match(r"^\d{1,4}$", w) and supplier_words:
                                        break
                                    supplier_words.append(w)
                                if supplier_words:
                                    supplier_name = " ".join(supplier_words)
                                    text = f"__FOURNISSEUR_COLONNE__: {supplier_name}\n" + text
                            except StopIteration:
                                pass
                    except Exception:
                        pass
                    pages_text.append(text)
            return "\n".join(pages_text)
        except Exception as e:
            return f"[ERREUR PDF] {e}"

    def _text_from_image(self, filepath: str) -> str:
        try:
            import pytesseract
            from PIL import Image, ImageOps
            img = Image.open(filepath)
            img = ImageOps.exif_transpose(img)          # photos de téléphone
            img = img.convert("L")                      # niveaux de gris
            # Une photo de 4000 px prend 10 à 30 s à lire ; 2000 px suffisent
            # largement pour une facture A4 et se lisent en 1 à 3 s.
            w, h = img.size
            scale = OCR_MAX_SIDE / max(w, h)
            if scale < 1:
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
            lang = os.getenv("OCR_LANG", "fra+eng")
            try:
                return pytesseract.image_to_string(
                    img, lang=lang, config="--oem 1 --psm 3", timeout=OCR_TIMEOUT)
            except RuntimeError:
                # Délai dépassé : on relance une seule fois en plus petit.
                img.thumbnail((1400, 1400))
                return pytesseract.image_to_string(img, lang=lang, timeout=OCR_TIMEOUT)
        except Exception as e:
            return f"[ERREUR OCR] {e}"

    # ──────────────────────────────────────────────────────────────────
    #  Point d'entrée principal → dict strict
    # ──────────────────────────────────────────────────────────────────
    def extract_fields(self, filepath: str) -> dict:
        """
        Extraction stricte selon le système prompt p.docx :
        - 8 champs obligatoires : fournisseur, désignation, HT, taux TVA,
          montant TVA, TTC, date (DD-MM-YYYY), statut
        - Vérification TTC = HT + TVA (tolérance 0.01)
        - Devise auto-détectée et normalisée : € → EUR, $ → USD, FCFA/XOF → XOF
        - Champ manquant → "Non disponible" (jamais bloquant)
        - Séparateurs ambigus gérés : "1 000,50" → 1000.50
        """
        text = self.extract_text(filepath)
        t    = text

        # ── Identification ──
        fournisseur    = self._get_supplier(t)    or "Non disponible"
        siret          = self._get_siret(t)
        adresse        = self._get_adresse(t)
        telephone      = self._get_telephone(t)
        email_fourn    = self._get_email(t)
        date_iso       = self._get_date(t)                          # YYYY-MM-DD (pour DB + tri)
        date_display   = self._normalize_date_output(date_iso)      # DD-MM-YYYY (pour affichage)
        numero_facture = self._get_numero_facture(t) or "Non disponible"
        devise         = self._get_devise_normalized(t)
        designation    = self._get_designation(t)

        # ── Montants STRICTEMENT visibles ──
        montant_ht  = self._get_montant_ht(t)
        montant_tva = self._get_montant_tva(t)
        taux_tva    = self._get_taux_tva(t)
        montant_ttc = self._get_montant_ttc(t)

        # ── Exonération explicite ──
        exonere = self._is_exonere(t)

        # ── Calcul comptable + vérification TTC = HT + TVA ──
        montant_ht, montant_tva_calc, montant_ttc, taux_final = \
            self._calcul_comptable_ci(
                montant_ht, montant_tva, montant_ttc, taux_tva, exonere
            )

        # Vérification cohérence TTC = HT + TVA (tolérance 0.01)
        # Utilise le montant TVA VISIBLE si disponible pour la vérification
        tva_pour_verif = montant_tva if montant_tva else montant_tva_calc
        erreur_calcul = None
        if montant_ht and tva_pour_verif and montant_ttc:
            diff = abs(montant_ttc - (montant_ht + tva_pour_verif))
            if diff > 0.01:
                erreur_calcul = f"TTC ({montant_ttc}) ≠ HT ({montant_ht}) + TVA ({tva_pour_verif})"
        
        # Préfère le montant TVA visible sur la facture
        if montant_tva:
            montant_tva_calc = montant_tva

        # TVA présente ?
        a_tva = (not exonere) and (taux_final > 0)

        # ── Statut de la facture ──
        statut = self._get_statut(t)

        # ── Articles ──
        articles = self._get_articles(t)

        # ── Autres ──
        mode_reglement = self._get_mode_reglement(t)
        echeance       = self._normalize_date_output(self._get_echeance(t))
        categorie      = self._guess_category(fournisseur or "", t)

        return {
            # ── 8 champs obligatoires (p.docx) ──
            "fournisseur":     fournisseur,
            "fournisseur_nom": fournisseur,
            "designation":     designation or categorie or "Non disponible",
            "montantHT":       montant_ht,
            "montant_ht":      montant_ht,
            "tauxTVA":         round(taux_final * 100, 2) if taux_final and taux_final <= 1 else (taux_final or 0),
            "tva":             round(taux_final * 100, 2) if taux_final and taux_final <= 1 else (taux_final or 0),
            "tva_montant":     montant_tva_calc,
            "montantTTC":      montant_ttc,
            "montant_ttc":     montant_ttc,
            # date_iso → stockée en DB (YYYY-MM-DD) pour tri chronologique
            # date_display → affiché (DD-MM-YYYY)
            "date":            date_iso   or "Non disponible",   # → DB
            "date_display":    date_display or "Non disponible", # → UI
            "statut":          statut,
            # ── Champs complémentaires ──
            "devise":          devise,
            "numeroFacture":   numero_facture,
            "siret":           siret,
            "adresse":         adresse,
            "telephone":       telephone,
            "email_fournisseur": email_fourn,
            "aTVA":            a_tva,
            "exonere":         exonere,
            "categorie":       categorie,
            "articles":        articles,
            "modeReglement":   mode_reglement,
            "echeance":        echeance,
            "erreur_calcul":   erreur_calcul,
            "texte_brut":      text[:800],
        }

    def is_invoice(self, filepath: str) -> bool:
        """
        Vérifie si le document est une facture ou un justificatif de paiement.
        Retourne True si au moins 2 indicateurs forts sont présents.
        Supporte FR, EN, DE et autres langues.
        """
        text = self.extract_text(filepath).lower()

        strong = [
            # ── Français ──
            r"\bfacture\b",
            r"\btotal\s*(ttc|ht|à payer|a payer)\b",
            r"\bmontant\s*(ttc|ht)\b",
            r"\btva\b",
            r"\bnet\s*à\s*payer\b",
            r"\bbon\s*de\s*commande\b",
            r"\bdevis\b",
            r"\bfournisseur\b",
            r"\bn[°o]\s*facture\b",
            r"\bréférence\b",
            r"\bdate\s*(d[e']?\s*)?facture\b",
            r"\bfcfa\b", r"\bxof\b",
            # ── Anglais ──
            r"\binvoice\b",
            r"\breceipt\b",
            r"\bamount\s*due\b",
            r"\btotal\s*amount\b",
            r"\bvat\b",
            r"\bpurchase\s*order\b",
            r"\bpayment\b",
            # ── Allemand ──
            r"\brechnung\b",          # facture
            r"\bquittung\b",          # reçu
            r"\bfahrkarte\b",         # billet
            r"\bticket\b",
            r"\bmwst\b",              # TVA
            r"\bsumme\b",             # total
            r"\bbetrag\b",            # montant
            r"\bauftragsnummer\b",    # numéro de commande
            r"\bsteuernummer\b",      # numéro fiscal
            r"\bgesamtbetrag\b",      # montant total
            r"\bzahlung\b",           # paiement
        ]
        score = sum(1 for pat in strong if re.search(pat, text, re.IGNORECASE))
        return score >= 2

    # ──────────────────────────────────────────────────────────────────
    #  Fournisseur
    # ──────────────────────────────────────────────────────────────────
    def _get_supplier(self, text: str) -> str | None:
        # 0. Annotation colonne gauche (injectée par _text_from_pdf)
        m = re.search(r"__FOURNISSEUR_COLONNE__:\s*(.+)", text)
        if m:
            val = m.group(1).strip()
            if len(val) > 2:
                return val

        # 1. NER
        if self.ner:
            try:
                ents = self.ner(text[:512])
                for e in ents:
                    if e.get("entity_group") == "ORG" and len(e["word"]) > 2:
                        return e["word"].strip()
            except Exception:
                pass

        # 2. Patterns explicites — section FOURNISSEUR/EMETTEUR
        patterns = [
            r"(?:FOURNISSEUR|Émetteur|Vendeur)\s*\n([^\n]{3,80})",
            r"(?:Émetteur|Vendeur|Fournisseur|Société|Entreprise)\s*[:\-]\s*(.+)",
            r"(?:De\s*:|From\s*:)\s*(.+)",
            # Patterns allemands / internationaux
            r"(?:Aussteller|Rechnungssteller|Verkäufer)\s*[:\-]?\s*(.+)",
            # "DB Fernverkehr AG/DB Regio AG, Stephensonstr..."
            r"\b((?:[A-Z][a-zA-ZÀ-ÿ&\-\.]+\s+){1,5}(?:AG|GmbH|SARL|SAS|SA|Ltd|Inc|Corp|KG|OHG|eV))\b",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip().split("\n")[0].strip()
                # Nettoie les suffixes d'adresse et préfixes parasites
                val = re.split(r",\s*\d", val)[0].strip()
                # Supprime les préfixes parasites type "Uhr. " "17:09 Uhr. "
                val = re.sub(r"^[\d:\.]+\s*Uhr\.\s*", "", val).strip()
                val = re.sub(r"^\w+\.\s+", "", val).strip()  # "Uhr. " → ""
                if len(val) > 2 and not re.match(
                    r"^(CLIENT|CUSTOMER|ACHETEUR|DESTINATAIRE|FACTURE|INVOICE|DATE|N°|REF|NOM\s*:|Online)",
                    val, re.IGNORECASE
                ):
                    return val

        # 3. Première ligne non vide — généralement le nom de l'émetteur
        skip = re.compile(
            r"^(FACTURE|INVOICE|DEVIS|BON\s*DE|N[°oº]|Ref|Date|Num[eé]ro|CLIENT|"
            r"CUSTOMER|ACHETEUR|DESTINATAIRE|NOM\s*:|ADRESSE|Online[\-\s]Ticket|\d|__FOURNISSEUR)",
            re.IGNORECASE
        )
        for line in text.splitlines():
            line = line.strip()
            if len(line) > 4 and not skip.match(line):
                return line
        return None

    # ──────────────────────────────────────────────────────────────────
    #  SIRET / NCC / RCCM
    # ──────────────────────────────────────────────────────────────────
    def _get_siret(self, text: str) -> str | None:
        patterns = [
            r"SIRET\s*[:\s]*([\w\-]{6,20})",
            r"NCC\s*[:\s]*([A-Z0-9]{4,20})",
            r"RCCM\s*[:\s]*([\w\-\/]+)",
            r"N°?\s*(?:fiscal|contribuable)\s*[:\s]*([A-Z0-9\-]{6,20})",
            # Allemand : "Steuernummer: 29/001/60002"
            r"Steuernummer\s*[:\s]*([\d\/\-]{6,20})",
            # "USt-IdNr / VAT number"
            r"(?:USt[\-\s]?IdNr|VAT\s*(?:number|no\.?|ID))\s*[:\s]*([A-Z]{2}[\d\-]{6,20})",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                return m.group(1).strip().replace(" ", "")
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Adresse
    # ──────────────────────────────────────────────────────────────────
    def _get_adresse(self, text: str) -> str | None:
        patterns = [
            r"(?:Adresse|Address|Siège)\s*[:\-]?\s*(.+?)(?:\n|$)",
            r"(\d{2,5}\s+(?:rue|avenue|bd|boulevard|allée|impasse|route)\s+.+)",
            r"((?:BP|B\.P\.)\s*\d+.+)",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if len(val) > 5:
                    return val.split("\n")[0].strip()
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Date — supporte DD/MM/YYYY, YYYY-MM-DD et "27 mars 2026"
    # ──────────────────────────────────────────────────────────────────
    _MOIS_FR = {
        "janvier":1,"février":2,"fevrier":2,"mars":3,"avril":4,
        "mai":5,"juin":6,"juillet":7,"août":8,"aout":8,
        "septembre":9,"octobre":10,"novembre":11,"décembre":12,"decembre":12
    }

    def _get_date(self, text: str) -> str | None:
        """
        Extrait la date de facturation strictement.
        Format de sortie interne : YYYY-MM-DD (converti en DD-MM-YYYY à l'affichage).
        Validation : jour 01-31, mois 01-12, année 1900-2100.
        """
        def _validate(y: int, m: int, d: int) -> str | None:
            """Valide et retourne YYYY-MM-DD ou None si invalide."""
            if not (1900 <= y <= 2100): return None
            if not (1 <= m <= 12):      return None
            if not (1 <= d <= 31):      return None
            # Validation jours max par mois
            import calendar
            try:
                max_day = calendar.monthrange(y, m)[1]
                if d > max_day: return None
            except Exception:
                pass
            return f"{y}-{m:02d}-{d:02d}"

        # 1. Contexte explicite — priorité maximale
        ctx_patterns = [
            r"(?:Date|Émis\s*le|Issued|Facture\s*du|Fait\s*[àa]|Date\s*d[e']?\s*facturation)\s*[:\s,]*(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})",
            r"(?:Date|Émis\s*le|Issued|Facture\s*du)\s*[:\s]*(\d{4})[/\-\.](\d{1,2})[/\-\.](\d{1,2})",
        ]
        for i, pat in enumerate(ctx_patterns):
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                if i == 0:  # DD/MM/YYYY
                    result = _validate(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                else:       # YYYY/MM/DD
                    result = _validate(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                if result:
                    return result

        # 2. Date littérale : "27 mars 2026"
        m = re.search(
            r"\b(\d{1,2})\s+(janvier|février|fevrier|mars|avril|mai|juin|juillet|"
            r"août|aout|septembre|octobre|novembre|décembre|decembre)\s+(\d{4})\b",
            text, re.IGNORECASE
        )
        if m:
            j, mois_str, a = int(m.group(1)), m.group(2).lower(), int(m.group(3))
            mois = self._MOIS_FR.get(mois_str, 0)
            if mois:
                return _validate(a, mois, j)

        # 3. Fallback : toutes les dates numériques, on prend la première valide
        for pat in [
            r"\b(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})\b",   # DD/MM/YYYY
            r"\b(\d{4})[/\-\.](\d{1,2})[/\-\.](\d{1,2})\b",   # YYYY/MM/DD
        ]:
            for m in re.finditer(pat, text):
                g = m.groups()
                if len(g[0]) == 4:  # YYYY/MM/DD
                    result = _validate(int(g[0]), int(g[1]), int(g[2]))
                else:               # DD/MM/YYYY
                    result = _validate(int(g[2]), int(g[1]), int(g[0]))
                if result:
                    return result
        return None

    def _normalize_date(self, raw: str) -> str | None:
        """Normalise une date brute vers YYYY-MM-DD (usage interne)."""
        raw = raw.strip()
        m = re.match(r"(\d{4})[/\-\.](\d{1,2})[/\-\.](\d{1,2})", raw)
        if m:
            return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        m = re.match(r"(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})", raw)
        if m:
            return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Numéro de facture
    # ──────────────────────────────────────────────────────────────────
    def _get_numero_facture(self, text: str) -> str | None:
        patterns = [
            # "Facture de vente Nº 2215161U26000000002"
            r"Facture\s+de\s+vente\s+N[°oº]?\s*[:\s#]*([A-Z0-9\-\/]{4,40})",
            # "Auftragsnummer: 4GBEC9" (allemand)
            r"Auftragsnummer\s*[:\s]*([A-Z0-9\-\/]{4,20})",
            # "Order number / Bon de commande"
            r"(?:Order\s*(?:number|no\.?)|Bon\s*de\s*commande)\s*[:\s#]*([A-Z0-9\-\/]{4,30})",
            # "FACTURE N° FAC-2024-1278"
            r"FACTURE\s+N[°oº]?\s*[:\s#]*([A-Z0-9\-\/]{4,40})",
            # "Numéro : FAC-2024-1278"
            r"(?:Num[eé]ro|N[°oº])\s*[:\s#]*([A-Z]{2,}[\-\/][\w\-\/]{3,30})",
            # "Invoice N° / N° Facture"
            r"(?:Invoice|N[°oº]\s*Facture|Num[eé]ro\s*Facture)\s*[:\s#]*([A-Z0-9\-\/]{4,30})",
            # "Réf / Ref"
            r"(?:Réf|Ref|Reference)\s*[:\s]*([A-Z0-9\-\/]{4,30})",
            # Fallback générique
            r"(?:Num[eé]ro|Number)\s*[:\s]+([A-Z0-9\-\/]{4,30})",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if len(val) >= 4:
                    return val
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Devise
    # ──────────────────────────────────────────────────────────────────
    def _normalize_date_output(self, date_iso: str | None) -> str | None:
        """
        Convertit YYYY-MM-DD → DD-MM-YYYY pour l'AFFICHAGE.
        La DB stocke toujours YYYY-MM-DD pour permettre le tri chronologique.
        """
        if not date_iso:
            return None
        import re
        # Déjà en DD-MM-YYYY → reconvertir en YYYY-MM-DD d'abord
        m = re.match(r"(\d{2})-(\d{2})-(\d{4})", date_iso)
        if m:
            return date_iso  # déjà DD-MM-YYYY, laisser tel quel
        # YYYY-MM-DD → DD-MM-YYYY
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date_iso)
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        return date_iso

    def _get_devise_normalized(self, text: str) -> str:
        """
        Détecte et normalise la devise selon p.docx :
        € → EUR, $ → USD, FCFA/XOF → XOF
        """
        if re.search(r"\bFCFA\b|\bXOF\b|F\s*CFA", text, re.IGNORECASE):
            return "XOF"
        if re.search(r"\bEUR\b|€", text):
            return "EUR"
        if re.search(r"\bUSD\b|\$", text):
            return "USD"
        if re.search(r"\bGBP\b|£", text):
            return "GBP"
        if re.search(r"\bXAF\b|BEAC", text, re.IGNORECASE):
            return "XAF"
        return "XOF"   # défaut Côte d'Ivoire

    def _get_statut(self, text: str) -> str:
        """
        Détecte le statut de la facture selon p.docx :
        payée | en attente | échéance dépassée | annulée
        """
        t = text.lower()
        if any(w in t for w in ["payée", "payee", "réglée", "reglee", "soldée", "soldee"]):
            return "payée"
        if any(w in t for w in ["annulée", "annulee", "annulé", "annule", "void", "cancelled"]):
            return "annulée"
        if any(w in t for w in ["échéance dépassée", "echeance depassee", "en retard",
                                  "overdue", "impayée", "impayee"]):
            return "échéance dépassée"
        # Vérifie si la date d'échéance est dépassée
        echeance_raw = self._get_echeance(text)
        if echeance_raw:
            try:
                from datetime import date
                import re
                m = re.match(r"(\d{4})-(\d{2})-(\d{2})", echeance_raw)
                if m:
                    ech = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                    if ech < date.today():
                        return "échéance dépassée"
            except Exception:
                pass
        return "en attente"

    def _get_devise(self, text: str) -> str:
        """Alias vers _get_devise_normalized pour compatibilité."""
        return self._get_devise_normalized(text)

    # ──────────────────────────────────────────────────────────────────
    #  Montants — STRICTEMENT visibles, AUCUN calcul
    # ──────────────────────────────────────────────────────────────────
    def _parse_amount(self, raw: str) -> float | None:
        """
        Nettoie et convertit une chaîne en float.
        Gère les séparateurs ambigus :
          "1 000,50" → 1000.50
          "1.000,50" → 1000.50
          "1,000.50" → 1000.50
          "87,75€"   → 87.75   (devise collée)
        PROTECTION : rejette les valeurs qui ressemblent à des dates.
        """
        if not raw:
            return None

        raw = raw.strip()

        # ── Rejette immédiatement les patterns de date ──
        if re.match(r"^\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{4}$", raw):
            return None
        if re.match(r"^\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2}$", raw):
            return None

        # Supprime symboles de devise collés (€, $, £, FCFA, XOF, EUR, USD...)
        raw = re.sub(r"[€$£]|FCFA|XOF|EUR|USD|GBP|XAF", "", raw, flags=re.IGNORECASE)

        # Supprime espaces insécables et normaux (séparateurs de milliers)
        raw = raw.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")

        # Détecte format :
        # "1.000,50" (DE/FR) → 1000.50
        if re.search(r"\d\.\d{3},", raw):
            raw = raw.replace(".", "").replace(",", ".")
        # "1,000.50" (EN) → 1000.50
        elif re.search(r"\d,\d{3}\.", raw):
            raw = raw.replace(",", "")
        # "1000,50" (FR/DE sans séparateur milliers) → 1000.50
        elif "," in raw and "." not in raw:
            raw = raw.replace(",", ".")
        # "1000.50" ou "1000" → déjà bon

        # Supprime tout sauf chiffres et point
        raw = re.sub(r"[^\d\.]", "", raw)

        try:
            v = float(raw)
            if v > 99_999_999:
                return None
            return v if v > 0 else None
        except ValueError:
            return None

    def _validate_ht_ttc(self, montant_ht, montant_ttc, taux_tva):
        """Conservé pour compatibilité — délègue à _calcul_comptable_ci."""
        ht, tva, ttc, _ = self._calcul_comptable_ci(
            montant_ht, None, montant_ttc, taux_tva, False
        )
        return ht, tva, ttc

    # ──────────────────────────────────────────────────────────────────
    #  Désignation / objet de la facture
    # ──────────────────────────────────────────────────────────────────
    def _get_designation(self, text: str) -> str | None:
        """Extrait la désignation principale — première ligne de prestation réelle."""
        # 1. Champ explicite FR/EN/DE
        patterns = [
            r"(?:Objet|Libellé|Libelle|Prestation|Nature)\s*[:\-]\s*(.+)",
            r"(?:Pour\s*:|Concerne\s*:|Re\s*:)\s*(.+)",
            r"(?:Facture\s*pour|Invoice\s*for)\s*[:\-]?\s*(.+)",
            # Allemand : "Leistung / Artikel / Beschreibung"
            r"(?:Leistung|Artikel|Beschreibung|Betreff)\s*[:\-]\s*(.+)",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = m.group(1).strip().split("\n")[0].strip()
                if 3 < len(val) < 120:
                    return val

        # 2. Première ligne après "Désignation / Description / Réf" (en-tête de tableau)
        m = re.search(
            r"(?:Désignation|Designation|Description|Réf)\s+(?:Montant|Qté|Prix|HT|P\.U|Preis).*?\n(.+)",
            text, re.IGNORECASE
        )
        if m:
            val = m.group(1).strip()
            if val and not re.match(r"(?:Total|TVA|TTC|Montant|Récap|Summe)", val, re.IGNORECASE):
                val = re.sub(r"\s+\d[\d\s\.,]*$", "", val).strip()
                if len(val) > 3:
                    return val

        # 3. Détection de type de document (billet, abonnement, etc.)
        doc_types = [
            (r"ICE\s+Fahrkarte|Bahnticket|Zugticket",          "Billet de train ICE"),
            (r"Flugticket|Boarding\s*Pass|Flight\s*ticket",    "Billet d'avion"),
            (r"Redevance\s+[Mm]ensuelle",                      "Redevance mensuelle"),
            (r"Abonnement|Subscription",                       "Abonnement"),
            (r"Prestation\s+de\s+service|Service\s+fee",       "Prestation de service"),
            (r"Fournitures?\s+de\s+bureau",                    "Fournitures de bureau"),
            (r"Carburant|Fuel",                                 "Carburant"),
        ]
        for pat, label in doc_types:
            if re.search(pat, text, re.IGNORECASE):
                return label

        return None

    def _is_exonere(self, text: str) -> bool:
        t = text.lower()
        return any(kw in t for kw in _EXONERATION_KEYWORDS)

    # ──────────────────────────────────────────────────────────────────
    #  Calcul comptable ivoirien (CGI – TVA 18%)
    # ──────────────────────────────────────────────────────────────────
    def _calcul_comptable_ci(
        self,
        montant_ht:  float | None,
        montant_tva: float | None,
        montant_ttc: float | None,
        taux_tva:    float | None,
        exonere:     bool,
    ) -> tuple:
        """
        Règles comptables ivoiriennes (CGI art. 339) :
          - TVA standard 18%, réduit 9%, exonéré 0%
          - Priorité aux montants visibles sur la facture
          - Taux inconnu → déduit depuis HT/TTC ou applique 18% par défaut
        Retourne (montant_ht, montant_tva, montant_ttc, taux_final)
        """
        # Normalise le taux : 18 → 0.18
        if taux_tva is not None and taux_tva > 1:
            taux_tva = taux_tva / 100

        # Détermine le taux effectif
        if exonere:
            taux_final = 0.0
        elif taux_tva is not None:
            taux_final = taux_tva
        else:
            if montant_ht and montant_ttc and montant_ttc > montant_ht:
                taux_deduit = (montant_ttc - montant_ht) / montant_ht
                for taux_ci in (TVA_CI_STD, TVA_CI_REDUIT):
                    if abs(taux_deduit - taux_ci) < 0.015:
                        taux_final = taux_ci
                        break
                else:
                    taux_final = TVA_CI_STD
            else:
                taux_final = TVA_CI_STD

        # Cas 0 : HT aberrant (> TTC) → annule HT
        if montant_ht and montant_ttc and montant_ht > montant_ttc * 1.01:
            montant_ht = None

        if exonere or taux_final == 0:
            if montant_ttc:
                montant_ht = montant_ttc
            elif montant_ht:
                montant_ttc = montant_ht
            montant_tva = 0.0

        elif montant_ht and montant_ttc:
            montant_tva = round(montant_ttc - montant_ht, 0)
            if montant_tva < 0:
                montant_tva = 0.0

        elif montant_ttc and not montant_ht:
            montant_ht  = round(montant_ttc / (1 + taux_final), 0)
            montant_tva = round(montant_ttc - montant_ht, 0)

        elif montant_ht and not montant_ttc:
            montant_tva = round(montant_ht * taux_final, 0)
            montant_ttc = round(montant_ht + montant_tva, 0)

        else:
            montant_tva = 0.0

        return montant_ht, montant_tva or 0.0, montant_ttc, taux_final

    def _get_montant_ht(self, text: str) -> float | None:
        """Montant HT VISIBLE — jamais calculé."""
        patterns = [
            r"(?:Montant\s*HT|Total\s*HT|Sous[\s\-]total\s*HT|Base\s*imposable)\s*[:\s]*([0-9][0-9\s\.,]*)",
            r"(?:Hors\s*taxe|Hors\s*TVA|Net\s*HT)\s*[:\s]*([0-9][0-9\s\.,]*)",
            r"\bHT\b\s*[:\s]+([0-9][0-9\s\.,]*)",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                v = self._parse_amount(m.group(1).split("\n")[0])
                if v:
                    return v
        return None

    def _get_montant_tva(self, text: str) -> float | None:
        """Montant TVA VISIBLE — ex: 'TVA (5%) : 158.60' ou 'TVA 18 % 234 900'."""
        patterns = [
            # "TVA (5%) : 158.60 EUR" ou "TVA (5%) : 158.60"
            r"TVA\s*\(?\s*\d+[,\.]?\d*\s*%\s*\)?\s*[:\s]+([0-9][0-9\s\.,]*)",
            # "TVA 18 % 234 900" — taux puis montant sur la même ligne
            r"TVA\s*\d+[,\.]?\d*\s*%\s+([0-9][0-9\s\.,]*)",
            # "Montant TVA : 234 900"
            r"(?:Montant\s*TVA|TVA\s*collectée)\s*[:\s]+([0-9][0-9\s\.,]*)",
            # "TVA : 234 900"
            r"\bTVA\b\s*[:\s]+([0-9][0-9\s\.,]*)",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                # Extrait uniquement le premier nombre (avant devise ou saut de ligne)
                raw = re.split(r"[A-Z€$£\n]", m.group(1))[0].strip()
                v = self._parse_amount(raw)
                if v:
                    return v
        return None

    def _get_taux_tva(self, text: str) -> float | None:
        """
        Taux TVA VISIBLE — retourne le taux en valeur décimale (0.05, 0.18, etc.)
        Exemples : 'TVA (5%)' → 0.05, 'TVA 18%' → 0.18, 'MwSt 19%' → 0.19
        """
        patterns = [
            r"TVA\s*\(?\s*(\d+[,\.]?\d*)\s*%\s*\)?",
            r"TVA\s*(\d+[,\.]?\d*)\s*%",
            r"(?:Taux|Rate)\s*(?:TVA|taxe)?\s*[:\s]*(\d+[,\.]?\d*)\s*%",
            r"(\d+[,\.]?\d*)\s*%\s*(?:TVA|taxe)",
            # Allemand : "MwSt (D) 19%" ou "MwSt 19%"
            r"MwSt\s*(?:\([A-Z]\))?\s*(\d+[,\.]?\d*)\s*%",
            r"(\d+[,\.]?\d*)\s*%\s*MwSt",
            # Anglais : "VAT 20%"
            r"VAT\s*(\d+[,\.]?\d*)\s*%",
            r"(\d+[,\.]?\d*)\s*%\s*VAT",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                try:
                    taux = float(m.group(1).replace(",", "."))
                    # Normalise toujours en décimal (0.05, 0.18...)
                    return taux / 100 if taux > 1 else taux
                except ValueError:
                    pass
        if re.search(r"exon[eé]r[eé]|hors\s*TVA|sans\s*TVA|non\s*assujetti", text, re.IGNORECASE):
            return 0.0
        return None

    def _get_montant_ttc(self, text: str) -> float | None:
        """Montant TTC VISIBLE — priorité au label le plus explicite."""
        patterns = [
            r"(?:Total\s*TTC|Montant\s*TTC|Net\s*[àa]\s*payer|Total\s*[àa]\s*payer)\s*[:\s]*([0-9][0-9\s\.,]*[€$£]?)",
            r"(?:Total\s*général|Grand\s*total|Arrêté\s*[àa])\s*[:\s]*([0-9][0-9\s\.,]*[€$£]?)",
            r"(?:Arrondi\s*[:\s])\s*([0-9][0-9\s\.,]*)\s*(?:F\s*CFA|FCFA|XOF)",
            r"(?:TOTAL|Solde\s*[àa]\s*payer)\s*[:\s]+([0-9][0-9\s\.,]*[€$£]?)",
            # Allemand : "Summe 87,75€" ou "Betrag 87,75€"
            r"(?:Summe|Gesamtbetrag|Rechnungsbetrag|Betrag)\s+([0-9][0-9\s\.,]*[€$£]?)",
            # Anglais : "Amount due / Total amount"
            r"(?:Amount\s*due|Total\s*amount|Amount\s*payable)\s*[:\s]*([0-9][0-9\s\.,]*[€$£]?)",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
            if m:
                v = self._parse_amount(m.group(1).split("\n")[0])
                if v:
                    return v
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Articles / lignes de facture
    # ──────────────────────────────────────────────────────────────────
    def _get_articles(self, text: str) -> list[dict]:
        """
        Tente d'extraire les lignes d'articles.
        Format attendu : Description  Qté  PU  Total
        """
        articles = []
        # Pattern : ligne avec description + 2-3 nombres
        pattern = re.compile(
            r"^(.{5,60}?)\s{2,}(\d[\d\s\.,]*)\s{2,}(\d[\d\s\.,]*)\s{2,}(\d[\d\s\.,]*)$",
            re.MULTILINE
        )
        for m in pattern.finditer(text):
            desc = m.group(1).strip()
            try:
                qte = self._parse_amount(m.group(2))
                pu  = self._parse_amount(m.group(3))
                tot = self._parse_amount(m.group(4))
                if desc and tot:
                    articles.append({
                        "description":  desc,
                        "quantite":     qte or 1,
                        "prixUnitaire": pu  or 0.0,
                        "total":        tot or 0.0,
                    })
            except Exception:
                pass
        return articles[:20]   # max 20 lignes

    # ──────────────────────────────────────────────────────────────────
    #  Téléphone du fournisseur
    # ──────────────────────────────────────────────────────────────────
    def _get_telephone(self, text: str) -> str | None:
        patterns = [
            # "Nº Tel : 0708315068" ou "N° Tel : ..."
            r"N[°oº]\s*T[eé]l\s*[:\.\-]?\s*([\+\d][\d\s\.\-\(\)]{7,18})",
            # "Téléphone / Tél / Phone / Mobile / Contact"
            r"(?:T[eé]l[eé]phone|T[eé]l|Phone|Mob(?:ile)?|Contact)\s*[:\.\-]?\s*([\+\d][\d\s\.\-\(\)]{7,18})",
            # Côte d'Ivoire +225
            r"\b(\+?225[\s\-]?[\d\s\-]{8,14})\b",
            # France +33
            r"\b(\+?33[\s\-]?[\d\s\-]{9,14})\b",
            # Format CI 10 chiffres commençant par 0 (pas suivi d'une heure HH:MM)
            r"\b(0[1-9](?:[\s\.\-]?\d{2}){4})\b(?!\s*[Uh:])",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val_raw = m.group(1).strip()
                # Rejette si ça ressemble à une date ou heure
                if re.match(r"^\d{2}\.\d{2}\.\d{4}", val_raw):
                    continue
                val_clean = re.sub(r"[\s\-\.]", "", val_raw)
                if len(val_clean) >= 8:
                    return val_raw
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Email du fournisseur
    # ──────────────────────────────────────────────────────────────────
    def _get_email(self, text: str) -> str | None:
        """
        Extrait l'email du fournisseur (émetteur).
        Priorité aux labels explicites (Mail:, Email:) avant la première occurrence.
        Si plusieurs emails, prend celui associé au fournisseur (avant le bloc Client).
        """
        # 1. Label explicite "Mail :" ou "Email :" — prend le premier trouvé
        m = re.search(
            r"(?:Mail|E[\-\s]?mail|Courriel)\s*[:\s]+([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
            text, re.IGNORECASE
        )
        if m:
            return m.group(1).strip()
        # 2. Fallback : première adresse email dans le texte
        m = re.search(
            r"\b([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\b", text
        )
        return m.group(1).strip() if m else None

    # ──────────────────────────────────────────────────────────────────
    #  Mode de règlement
    # ──────────────────────────────────────────────────────────────────
    def _get_mode_reglement(self, text: str) -> str | None:
        mapping = {
            "Virement":    [r"virement", r"wire\s*transfer", r"bank\s*transfer"],
            "Chèque":      [r"chèque", r"cheque", r"check"],
            "CB":          [r"\bcb\b", r"carte\s*bancaire", r"carte\s*de\s*crédit",
                            r"visa", r"mastercard"],
            "Prélèvement": [r"prélèvement", r"prelevement", r"débit\s*automatique"],
            "Espèces":     [r"espèces", r"especes", r"cash"],
            "Mobile":      [r"wave", r"orange\s*money", r"mtn\s*money", r"moov\s*money"],
        }
        for mode, pats in mapping.items():
            for pat in pats:
                if re.search(pat, text, re.IGNORECASE):
                    return mode
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Échéance
    # ──────────────────────────────────────────────────────────────────
    def _get_echeance(self, text: str) -> str | None:
        patterns = [
            r"(?:Échéance|Echeance|Due\s*date|Date\s*limite|Payer\s*avant)\s*[:\s]*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{4})",
            r"(?:Échéance|Echeance|Due\s*date)\s*[:\s]*(\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2})",
        ]
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                return self._normalize_date(m.group(1))
        return None

    # ──────────────────────────────────────────────────────────────────
    #  Catégorie automatique
    # ──────────────────────────────────────────────────────────────────
    def _guess_category(self, fournisseur: str, text: str) -> str:
        combined = (fournisseur + " " + text[:300]).lower()
        for cat, keywords in _CAT_KEYWORDS.items():
            for kw in keywords:
                if kw in combined:
                    return cat
        return "Autre"
