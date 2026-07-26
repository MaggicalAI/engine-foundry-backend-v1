from functools import lru_cache

from fastapi import Header, HTTPException

from maggical.domain.schemas import OperatorContext
from maggical.platform.database import initialize_database
from maggical.platform.store import RuntimeStore


@lru_cache
def get_store() -> RuntimeStore:
    initialize_database()
    return RuntimeStore()


def get_operator_context(
    x_operator_id: str = Header(default="usr_ops"),
    x_organization_id: str = Header(default="org_demo"),
) -> OperatorContext:
    store = get_store()
    try:
        organization = store.get(store.organizations, x_organization_id, "organization")
        user = store.get(store.users, x_operator_id, "user")
    except Exception as exc:
        raise HTTPException(status_code=401, detail="operator context is not valid") from exc
    if user.organization_id != organization.id:
        raise HTTPException(status_code=403, detail="operator is outside organization")
    return OperatorContext(
        operator_id=user.id,
        organization_id=organization.id,
        roles=user.roles,
    )
