"""Case registry."""

from .delivery import Delivery
from .kettle import Kettle
from .payment import Payment

CASES = {"1": Kettle, "2": Delivery, "3": Payment}


def load_case(number):
    return CASES[str(number)]
