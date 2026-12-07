"""Importing this package registers the whole verification rulebook."""
from te_rules.verification.rules import consistency, integrity, internal, kyc, shipment, ucp_isbp

__all__ = ["consistency", "integrity", "internal", "kyc", "shipment", "ucp_isbp"]
