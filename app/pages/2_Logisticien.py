"""Page Logisticien du tableau de bord (logique dans src/app/donnees_app.py, affichage commun dans app/main.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402

PROFIL = "Logisticien"


def afficher(st=None):
    """Affiche uniquement le profil Logisticien."""
    return main.main(st, profil=PROFIL)


if __name__ == "__main__":
    afficher()
