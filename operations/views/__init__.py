from dotsales.registrar import Registrar

from ..services import INBOUND, OUTBOUND

router = Registrar()
TRADE = INBOUND | OUTBOUND

from . import offline, receipts, workspace  # noqa: E402,F401
