"""Importing this package registers the whole verification rulebook."""
from te_rules.verification.rules import consistency, content, integrity, internal, kyc, shipment, ucp_isbp

__all__ = ["consistency", "content", "integrity", "internal", "kyc", "shipment", "ucp_isbp"]
