"""
Détection d'anomalies – utilise SQLite via db_manager.
"""
import os
from core.db_manager import (
    get_all_factures, save_facture, check_duplicate
)


class AnomalyDetector:
    """Détecte doublons, TVA incohérente et montants aberrants."""

    def __init__(self, csv_path: str = None):
        # csv_path ignoré – on utilise SQLite
        self._load_data()
        self._train_isolation_forest()

    def _load_data(self):
        import pandas as pd
        rows = get_all_factures()
        self.df = pd.DataFrame(rows) if rows else pd.DataFrame()
        if not self.df.empty and "montant_ttc" in self.df.columns:
            import pandas as pd
            self.df["montant_ttc"] = pd.to_numeric(
                self.df["montant_ttc"], errors="coerce"
            ).fillna(0)

    def _train_isolation_forest(self):
        self.iso_forest = None
        if len(self.df) >= 10:
            try:
                from sklearn.ensemble import IsolationForest
                amounts = self.df["montant_ttc"].dropna().values.reshape(-1, 1)
                self.iso_forest = IsolationForest(contamination=0.1, random_state=42)
                self.iso_forest.fit(amounts)
            except Exception:
                pass

    def save(self, filepath: str, data: dict, user_id: int = None, dossier_id: int = None):
        """Sauvegarde une facture en base SQLite."""
        data["filepath"] = filepath
        save_facture(data, user_id=user_id, dossier_id=dossier_id)
        # Avant : toute la base était relue après chaque facture. Les doublons
        # sont vérifiés directement en base (check_duplicate) ; il suffit donc
        # d'ajouter le montant en mémoire.
        try:
            import pandas as pd
            ttc = data.get("montant_ttc", data.get("montantTTC"))
            row = pd.DataFrame([{"montant_ttc": float(ttc or 0)}])
            self.df = pd.concat([self.df, row], ignore_index=True)
        except Exception:
            pass

    def detect_all(self, inv: dict) -> list:
        anomalies = []
        if self.detect_duplicate(inv):
            anomalies.append("DOUBLON")
        if self.detect_tva_error(inv):
            anomalies.append("TVA_INCOHERENTE")
        if self.detect_aberrant_amount(inv):
            anomalies.append("MONTANT_ABERRANT")
        return anomalies

    def detect_duplicate(self, inv: dict) -> bool:
        if not inv.get("montant_ttc"):
            return False
        return check_duplicate(
            inv.get("fournisseur", ""),
            float(inv["montant_ttc"])
        )

    def detect_tva_error(self, inv: dict) -> bool:
        ht  = inv.get("montant_ht")
        ttc = inv.get("montant_ttc")
        tva = inv.get("tva", 18.0)
        if ht is None or ttc is None:
            return False
        return abs(ht * (1 + tva / 100) - ttc) > 0.01

    def detect_aberrant_amount(self, inv: dict) -> bool:
        if self.iso_forest is None or not inv.get("montant_ttc"):
            return False
        try:
            return self.iso_forest.predict([[inv["montant_ttc"]]])[0] == -1
        except Exception:
            return False
