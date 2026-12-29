from uuid import uuid4

from arkheaven.runtime.limits import hash_subject

BOT = uuid4()


def test_addresses_are_not_readable_and_differ_between_bots() -> None:
    hashed = hash_subject(BOT, "ip", "203.0.113.7")
    assert b"203.0.113.7" not in hashed and len(hashed) == 32
    assert hashed == hash_subject(BOT, "ip", "203.0.113.7")
    assert hashed != hash_subject(BOT, "ip", "203.0.113.8")
    assert hashed != hash_subject(uuid4(), "ip", "203.0.113.7")


def test_one_ipv6_network_counts_as_one_address() -> None:
    home = hash_subject(BOT, "ip", "2001:db8:1:2::1")
    assert home == hash_subject(BOT, "ip", "2001:db8:1:2:aaaa::9")
    assert home != hash_subject(BOT, "ip", "2001:db8:1:3::1")


def test_ipv4_written_as_ipv6_is_the_same_address() -> None:
    assert hash_subject(BOT, "ip", "::ffff:203.0.113.7") == hash_subject(BOT, "ip", "203.0.113.7")
