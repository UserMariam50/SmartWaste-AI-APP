from fastapi import APIRouter

from ..controllers import integration_controller
from ..nosql.connection import get_db

router = APIRouter(prefix="/integration", tags=["Integration NoSQL / SQL"])


@router.get("/status")
def integration_status():
    """Etat de la frontiere SQL vs couche NoSQL active."""
    return integration_controller.get_integration_status()


@router.get("/reconcile")
def reconcile():
    """Controle de coherence NoSQL et preparation du rapprochement avec PostgreSQL."""
    return integration_controller.get_reconciliation(get_db())


@router.get("/contract")
def contract():
    """Contrat d'echange JSON documente pour les resultats YOLO / PostgreSQL."""
    return integration_controller.get_exchange_contract()
