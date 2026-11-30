"""SEP-51 XDR-JSON: the conversions the generated `_to_json` and `_from_json` use.

Values go to and come from "JSON values": what `json.loads` returns and `json.dumps`
accepts. Reading is as strict as binary decoding: anything that is not a valid
SEP-51 representation raises `XdrJsonError`, which names the type and field.

A function named `read_...` takes a JSON value and a description of where it goes,
such as `"Transaction.fee"`, followed by its own arguments, and returns the XDR value. A
function named `write_...` takes an XDR value and returns its JSON. The values that are
written as they are, or by a method of their own, such as `bytes.hex`, have no function
to write them.
"""

import re
from collections.abc import Callable, Mapping
from typing import Final, NoReturn, TypeVar

import stellar_strkey as strkey

from . import _integers
from ._codec import check_max_depth
from ._errors import XdrDepthError, XdrJsonError
from ._integers import INT32, INT64, UINT32, UINT64, Bounds, out_of_range

_UINT64_MASK: Final = UINT64[1]

# Canonical base 10: no sign but a minus, no leading zeros, no "-0".
_DECIMAL: Final = re.compile(r"-?[1-9][0-9]*|0")
# One character class, not a group of two repeated: matching a repeated group keeps
# state for every repetition, which took over 100 MB for a string of 2 MB.
_HEX_DIGITS: Final = re.compile(r"[0-9a-fA-F]*")
_SCHEMA: Final = "$schema"

# What a message quotes of the input, other than an integer.
_MAX_SHOWN_LENGTH: Final = 40
# How many of the unknown keys of an object a message names.
_MAX_SHOWN_KEYS: Final = 3
# The longest strings of a 64-bit and of a 256-bit integer, with room for a sign. The
# length is checked before int() is called, which refuses more than 4,300 digits.
_MAX_INT64_LENGTH: Final = 20
_MAX_INT256_LENGTH: Final = 80
_PRINTABLE_ASCII: Final = range(0x20, 0x7F)
_ASSET_CODE4_SIZE: Final = 4
_ASSET_CODE12_SIZE: Final = 12

_K = TypeVar("_K")
_T = TypeVar("_T")
_V = TypeVar("_V")


class JsonWriter:
    """Tracks the depth while converting a value to JSON."""

    __slots__ = ("depth", "max_depth")

    def __init__(self, max_depth: int) -> None:
        self.depth = 0
        self.max_depth = check_max_depth(max_depth)

    def enter(self) -> None:
        """Count one more level of nesting of a recursive type."""
        self.depth += 1
        if self.depth > self.max_depth:
            msg = f"value nested deeper than max_depth={self.max_depth}"
            raise XdrDepthError(msg)


class JsonReader:
    """Tracks the depth while converting JSON to a value."""

    __slots__ = ("depth", "max_depth")

    def __init__(self, max_depth: int) -> None:
        self.depth = 0
        self.max_depth = check_max_depth(max_depth)

    def enter(self) -> None:
        """Count one more level of nesting of a recursive type."""
        self.depth += 1
        if self.depth > self.max_depth:
            msg = f"JSON nested deeper than max_depth={self.max_depth}"
            raise XdrDepthError(msg)


def encode_json(convert: Callable[[JsonWriter], _T], max_depth: int) -> _T:
    """Convert to JSON, turning a too deep recursion into `XdrDepthError`."""
    try:
        return convert(JsonWriter(max_depth))
    except RecursionError:
        msg = "value nested deeper than Python's recursion limit"
        raise XdrDepthError(msg) from None


def decode_json(
    convert: Callable[[object, JsonReader], _T], value: object, max_depth: int
) -> _T:
    """Convert from JSON, turning a too deep recursion into `XdrDepthError`."""
    try:
        return convert(value, JsonReader(max_depth))
    except RecursionError:
        msg = "JSON nested deeper than Python's recursion limit"
        raise XdrDepthError(msg) from None


def _fail(where: str, message: str) -> NoReturn:
    msg = f"{where}: {message}"
    raise XdrJsonError(msg)


def _kind(value: object) -> str:  # noqa: PLR0911 - one return per kind of JSON
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, int | float):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "an array"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__


def _expected(where: str, expected: str, value: object) -> NoReturn:
    _fail(where, f"expected {expected}, got {_kind(value)}")


def show(value: object) -> str:
    """Quote part of the input in a message, which stays short whatever the input."""
    if isinstance(value, int) and not isinstance(value, bool):
        return _integers.show(value)
    if type(value) is str and len(value) > _MAX_SHOWN_LENGTH:
        # Only the start is shown, so only that is quoted: the repr of a string can
        # be several times as long as the string.
        value = value[:_MAX_SHOWN_LENGTH]
    text = repr(value)
    if len(text) <= _MAX_SHOWN_LENGTH:
        return text
    return f"{text[: _MAX_SHOWN_LENGTH - 3]}..."


# --- Numbers and booleans -------------------------------------------------------


def _number(value: object, where: str, bounds: Bounds, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        _expected(where, "an integer", value)
    if not bounds[0] <= value <= bounds[1]:
        _fail(where, out_of_range(value, name))
    # A subclass, such as an IntEnum member, is stored as a plain int, like constructors
    # store it.
    return value if value.__class__ is int else int(value)


def read_int32(value: object, where: str) -> int:
    """Read a signed 32-bit integer, which SEP-51 writes as a JSON number."""
    return _number(value, where, INT32, "int32")


def read_uint32(value: object, where: str) -> int:
    """Read an unsigned 32-bit integer, which SEP-51 writes as a JSON number."""
    return _number(value, where, UINT32, "uint32")


def _decimal(value: object, where: str, bounds: Bounds, name: str) -> int:
    # SEP-51 writes 64-bit integers as strings, since JSON numbers can't hold them
    # exactly in many languages. Numbers are accepted too, as earlier versions of
    # SEP-51 wrote them.
    if isinstance(value, str):
        if len(value) > _MAX_INT64_LENGTH or _DECIMAL.fullmatch(value) is None:
            _fail(where, f"{show(value)} is not a 64-bit base 10 integer")
        number = int(value)
    elif isinstance(value, int) and not isinstance(value, bool):
        number = value if value.__class__ is int else int(value)
    else:
        _expected(where, "an integer string", value)
    if not bounds[0] <= number <= bounds[1]:
        _fail(where, out_of_range(number, name))
    return number


def read_int64(value: object, where: str) -> int:
    """Read a signed 64-bit integer from a string or a number."""
    return _decimal(value, where, INT64, "int64")


def read_uint64(value: object, where: str) -> int:
    """Read an unsigned 64-bit integer from a string or a number."""
    return _decimal(value, where, UINT64, "uint64")


def read_boolean(value: object, where: str) -> bool:
    """Read a boolean."""
    if not isinstance(value, bool):
        _expected(where, "a boolean", value)
    return value


def _big(value: object, where: str, bounds: Bounds, name: str) -> int:
    if not isinstance(value, str):
        _expected(where, "an integer string", value)
    if len(value) > _MAX_INT256_LENGTH or _DECIMAL.fullmatch(value) is None:
        _fail(where, f"{show(value)} is not a base 10 integer")
    number = int(value)
    if not bounds[0] <= number <= bounds[1]:
        _fail(where, out_of_range(number, name))
    return number


def read_uint128(value: object, where: str) -> tuple[int, int]:
    """Read a `UInt128Parts`, which SEP-51 writes as one integer string: (hi, lo)."""
    number = _big(value, where, (0, 2**128 - 1), "uint128")
    return number >> 64, number & _UINT64_MASK


def read_int128(value: object, where: str) -> tuple[int, int]:
    """Read an `Int128Parts`, written as one integer string: (hi, lo)."""
    number = _big(value, where, (-(2**127), 2**127 - 1), "int128")
    return number >> 64, number & _UINT64_MASK


def read_uint256(value: object, where: str) -> tuple[int, int, int, int]:
    """Read a `UInt256Parts`, written as one integer string: (hi_hi, ..., lo_lo)."""
    number = _big(value, where, (0, 2**256 - 1), "uint256")
    return _split256(number)


def read_int256(value: object, where: str) -> tuple[int, int, int, int]:
    """Read an `Int256Parts`, written as one integer string: (hi_hi, ..., lo_lo)."""
    number = _big(value, where, (-(2**255), 2**255 - 1), "int256")
    return _split256(number)


def _split256(number: int) -> tuple[int, int, int, int]:
    # The arithmetic shift keeps the sign in the highest part.
    return (
        number >> 192,
        (number >> 128) & _UINT64_MASK,
        (number >> 64) & _UINT64_MASK,
        number & _UINT64_MASK,
    )


def write_int128(hi: int, lo: int) -> str:
    """Write the parts of a 128-bit integer as one integer string."""
    return str((hi << 64) | lo)


def write_int256(hi_hi: int, hi_lo: int, lo_hi: int, lo_lo: int) -> str:
    """Write the parts of a 256-bit integer as one integer string."""
    return str((hi_hi << 192) | (hi_lo << 128) | (lo_hi << 64) | lo_lo)


# --- Opaque data and strings ----------------------------------------------------


def _hex_text(value: object, where: str) -> str:
    """The text of hex data: a string with two characters for every byte.

    The length is checked by the caller before the characters are, so that input much
    longer than its type allows is rejected without being read.
    """
    if not isinstance(value, str):
        _expected(where, "a hex string", value)
    if len(value) % 2:
        _fail(where, f"{show(value)} is not hex with two digits per byte")
    return value


def _from_hex(text: str, where: str) -> bytes:
    # bytes.fromhex alone would accept spaces between bytes.
    if _HEX_DIGITS.fullmatch(text) is None:
        _fail(where, f"{show(text)} is not hex with two digits per byte")
    return bytes.fromhex(text)


def read_hex_fixed(value: object, where: str, size: int) -> bytes:
    """Read fixed-length opaque data from hex."""
    text = _hex_text(value, where)
    if len(text) != 2 * size:
        _fail(where, f"expected {size} bytes, got {len(text) // 2}")
    return _from_hex(text, where)


def read_hex_var(value: object, where: str, max_size: int | None) -> bytes:
    """Read variable-length opaque data from hex."""
    text = _hex_text(value, where)
    if max_size is not None and len(text) > 2 * max_size:
        _fail(where, f"expected at most {max_size} bytes, got {len(text) // 2}")
    return _from_hex(text, where)


_ESCAPES: Final = {0: "\\0", 9: "\\t", 10: "\\n", 13: "\\r", 92: "\\\\"}
_UNESCAPES: Final = {"0": 0, "t": 9, "n": 10, "r": 13, "\\": 92}


def write_string(data: bytes) -> str:
    """Write a string: printable ASCII as it is, every other byte escaped."""
    if data.isascii() and data.isalnum():
        return data.decode("ascii")
    parts: list[str] = []
    for byte in data:
        if byte in _ESCAPES:
            parts.append(_ESCAPES[byte])
        elif byte in _PRINTABLE_ASCII:
            parts.append(chr(byte))
        else:
            parts.append(f"\\x{byte:02x}")
    return "".join(parts)


def read_escaped(value: object, where: str) -> bytes:
    """Read a string, written with SEP-51 escapes.

    Characters outside ASCII are accepted as they are and stand for their UTF-8
    encoding, so that text can be typed without escaping it.
    """
    if not isinstance(value, str):
        _expected(where, "a string", value)
    try:
        if "\\" not in value:
            return value.encode()
        return _unescape(value, where)
    except UnicodeEncodeError:
        # json.loads accepts a lone surrogate, such as "\ud800", which has no UTF-8.
        _fail(where, "a lone surrogate has no UTF-8 encoding")


def _unescape(value: str, where: str) -> bytes:
    result = bytearray()
    i = 0
    while i < len(value):
        c = value[i]
        if c != "\\":
            result += c.encode()
            i += 1
            continue
        code = value[i + 1 : i + 2]
        if code in _UNESCAPES:
            result.append(_UNESCAPES[code])
            i += 2
        elif code == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", value[i + 2 : i + 4]):
            result.append(int(value[i + 2 : i + 4], 16))
            i += 4
        else:
            _fail(where, f"invalid escape {show(value[i : i + 4])}")
    return bytes(result)


def read_string(value: object, where: str, max_size: int | None) -> bytes:
    """Read a string and check its length in bytes."""
    data = read_escaped(value, where)
    if max_size is not None and len(data) > max_size:
        _fail(where, f"expected at most {max_size} bytes, got {len(data)}")
    return data


def write_asset_code4(code: bytes) -> str:
    """Write an `AssetCode4`: the code without its trailing zero bytes."""
    return write_string(code.rstrip(b"\0"))


def write_asset_code12(code: bytes) -> str:
    """Write an `AssetCode12`: trailing zero bytes removed, but at least 5 bytes.

    Keeping 5 bytes tells it apart from an `AssetCode4`.
    """
    return write_string(code.rstrip(b"\0").ljust(_ASSET_CODE4_SIZE + 1, b"\0"))


def read_asset_code4(value: object, where: str) -> bytes:
    """Read an `AssetCode4`: at most 4 bytes, padded with zero bytes."""
    data = read_escaped(value, where)
    if len(data) > _ASSET_CODE4_SIZE:
        _fail(where, f"expected at most 4 bytes, got {len(data)}")
    return data.ljust(_ASSET_CODE4_SIZE, b"\0")


def read_asset_code12(value: object, where: str) -> bytes:
    """Read an `AssetCode12`: 5 to 12 bytes, padded with zero bytes."""
    data = read_escaped(value, where)
    if not _ASSET_CODE4_SIZE < len(data) <= _ASSET_CODE12_SIZE:
        _fail(where, f"expected 5 to 12 bytes, got {len(data)}")
    return data.ljust(_ASSET_CODE12_SIZE, b"\0")


def read_asset_code(value: object, where: str) -> bytes:
    """Read an `AssetCode`, whose length says which arm it is.

    Up to 4 bytes is an `AssetCode4`, which may be empty when its code is all zero
    bytes; 5 to 12 bytes is an `AssetCode12`.
    """
    data = read_escaped(value, where)
    if len(data) > _ASSET_CODE12_SIZE:
        _fail(where, f"expected at most 12 bytes, got {len(data)}")
    return data


# --- Containers -----------------------------------------------------------------


def read_array(value: object, where: str, max_count: int | None) -> list[object]:
    """Read a variable-length array."""
    if not isinstance(value, list):
        _expected(where, "an array", value)
    items: list[object] = value  # pyright: ignore[reportUnknownVariableType]
    if max_count is not None and len(items) > max_count:
        _fail(where, f"expected at most {max_count} items, got {len(items)}")
    return items


def read_items(
    values: list[object], where: str, read: Callable[[object], _V]
) -> tuple[_V, ...]:
    """Read the items of an array, saying which item is wrong if one is.

    An array on a cycle, such as the items of `SCVal.Vec`, is read by a loop in the
    generated code instead, which calls `item_error`: this function would take a stack
    frame at every level of nesting.
    """
    result: list[_V] = []
    for i, value in enumerate(values):
        try:
            result.append(read(value))
        except XdrJsonError as e:
            raise item_error(where, i, e) from None
    return tuple(result)


def item_error(where: str, index: int, error: XdrJsonError) -> XdrJsonError:
    """The error of an item of an array, saying which item it is."""
    return XdrJsonError(f"{where}[{index}]: {error}")


def read_array_fixed(value: object, where: str, count: int) -> list[object]:
    """Read a fixed-length array."""
    items = read_array(value, where, None)
    if len(items) != count:
        _fail(where, f"expected {count} items, got {len(items)}")
    return items


def read_fields(
    value: object,
    where: str,
    names: tuple[str, ...],
    optional: frozenset[str] = frozenset(),
) -> Mapping[str, object]:
    """Read the object of a struct, which must have exactly its fields.

    An optional field may be left out, which reads as null, and a `$schema` key is
    allowed and ignored, as SEP-51 specifies.
    """
    if not isinstance(value, dict):
        _expected(where, "an object", value)
    obj: dict[str, object] = value  # pyright: ignore[reportUnknownVariableType]
    if len(obj) != len(names) or obj.keys() != set(names):
        keys = set(obj) - {_SCHEMA}
        missing = [n for n in names if n not in keys and n not in optional]
        unknown = sorted(show(k) for k in keys - set(names))
        if missing:
            _fail(where, f"missing {', '.join(missing)}")
        if unknown:
            # The first few: an object can have any number of keys.
            shown = ", ".join(unknown[:_MAX_SHOWN_KEYS])
            more = len(unknown) - _MAX_SHOWN_KEYS
            _fail(where, f"unknown {shown}{f' and {more} more' if more > 0 else ''}")
    return obj


def read_union(
    value: object, where: str, arms: Mapping[str, _V], void: frozenset[str]
) -> tuple[_V, object]:
    """Read a union: the name of a void arm, or an object with one key.

    Returns the arm and the JSON value of its payload, `None` for a void arm.
    `{"name": null}` is accepted for a void arm too, and `$schema` is ignored.
    """
    if isinstance(value, str):
        if value in void:
            return arms[value], None
        if value in arms:
            _fail(where, f"{show(value)} needs a value")
        _fail(where, f"unknown arm {show(value)}")
    if not isinstance(value, dict):
        _expected(where, "a string or an object", value)
    obj: dict[str, object] = value  # pyright: ignore[reportUnknownVariableType]
    keys = [k for k in obj if k != _SCHEMA]
    if len(keys) != 1:
        _fail(where, f"expected one key, got {len(keys)}")
    key = keys[0]
    if key not in arms:
        _fail(where, f"unknown arm {show(key)}")
    payload = obj[key]
    if key in void and payload is not None:
        _fail(where, f"{show(key)} holds no value")
    return arms[key], payload


def read_enum(value: object, where: str, members: Mapping[str, _V]) -> _V:
    """Read an enum member from its name."""
    if not isinstance(value, str):
        _expected(where, "a string", value)
    member = members.get(value)
    if member is None:
        _fail(where, f"unknown member {show(value)}")
    return member


def inverse(names: Mapping[_K, str]) -> dict[str, _K]:
    """Map JSON names back to members."""
    return {name: member for member, name in names.items()}


# --- Strkeys --------------------------------------------------------------------


def read_strkey(value: object, where: str) -> strkey.Strkey:
    """Read any strkey."""
    if not isinstance(value, str):
        _expected(where, "a strkey string", value)
    try:
        return strkey.parse(value)
    except strkey.StrkeyError as e:
        _fail(where, str(e))


def wrong_strkey(where: str, key: strkey.Strkey) -> NoReturn:
    """Report a valid strkey of a type the field doesn't take."""
    _fail(where, f"a {type(key).__name__} strkey is not allowed here")


def write_account(key: bytes) -> str:
    """Write an ed25519 public key as a G... strkey."""
    return str(strkey.Ed25519PublicKey(key))


def write_muxed_account(key: bytes, id_: int) -> str:
    """Write a muxed account as an M... strkey."""
    return str(strkey.MuxedEd25519Account(key, id_))


def write_contract(hash_: bytes) -> str:
    """Write a contract ID as a C... strkey."""
    return str(strkey.Contract(hash_))


def write_muxed_contract(hash_: bytes, id_: int) -> str:
    """Write a muxed contract as a W... strkey."""
    return str(strkey.MuxedContract(hash_, id_))


def write_liquidity_pool(hash_: bytes) -> str:
    """Write a liquidity pool ID as an L... strkey."""
    return str(strkey.LiquidityPool(hash_))


def write_claimable_balance(hash_: bytes) -> str:
    """Write a claimable balance ID as a B... strkey."""
    return str(strkey.ClaimableBalance(hash_))


def write_pre_auth_tx(hash_: bytes) -> str:
    """Write a pre-authorized transaction signer as a T... strkey."""
    return str(strkey.PreAuthTx(hash_))


def write_hash_x(hash_: bytes) -> str:
    """Write a hash(x) signer as an X... strkey."""
    return str(strkey.HashX(hash_))


def write_signed_payload(key: bytes, payload: bytes) -> str:
    """Write a signed payload signer as a P... strkey.

    XDR allows an empty payload, but a strkey needs 1 to 64 bytes, so such a value has
    no SEP-51 representation.
    """
    try:
        return str(strkey.Ed25519SignedPayload(key, payload))
    except ValueError as e:
        msg = f"SignerKeyEd25519SignedPayload has no SEP-51 representation: {e}"
        raise XdrJsonError(msg) from None


def read_contract(value: object, where: str) -> bytes:
    """Read a C... strkey."""
    key = read_strkey(value, where)
    if not isinstance(key, strkey.Contract):
        wrong_strkey(where, key)
    return key.hash


def read_liquidity_pool(value: object, where: str) -> bytes:
    """Read an L... strkey."""
    key = read_strkey(value, where)
    if not isinstance(key, strkey.LiquidityPool):
        wrong_strkey(where, key)
    return key.hash


def read_muxed_account(value: object, where: str) -> tuple[bytes, int]:
    """Read an M... strkey: (key, id)."""
    key = read_strkey(value, where)
    if not isinstance(key, strkey.MuxedEd25519Account):
        wrong_strkey(where, key)
    return key.key, key.id


def read_muxed_contract(value: object, where: str) -> tuple[bytes, int]:
    """Read a W... strkey: (hash, id)."""
    key = read_strkey(value, where)
    if not isinstance(key, strkey.MuxedContract):
        wrong_strkey(where, key)
    return key.hash, key.id


def read_signed_payload(value: object, where: str) -> tuple[bytes, bytes]:
    """Read a P... strkey: (key, payload)."""
    key = read_strkey(value, where)
    if not isinstance(key, strkey.Ed25519SignedPayload):
        wrong_strkey(where, key)
    return key.key, key.payload
