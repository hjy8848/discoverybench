"""Case registry."""

from .accounts import Accounts, AccountsControl
from .controls import DeliveryControl, PaymentControl
from .coupon import Coupon
from .delivery import Delivery
from .kettle import Kettle
from .meeting import Meeting
from .payment import Payment
from .power import Power
from .purchase import Purchase
from .rota import Rota
from .shift import PARTS, Shift

CASES = {"1": Kettle, "2": Delivery, "3": Payment, "4": Meeting, "5": Purchase, "6": Rota,
         "7": Accounts, "8": Power, "9": Coupon, "10": DeliveryControl, "11": AccountsControl,
         "12": PaymentControl}

# The combined shift is run on its own; "all" still means the twelve single cases.
SHIFT = "shift"
ALL = {**CASES, SHIFT: Shift}


def load_case(number):
    return ALL[str(number)]
