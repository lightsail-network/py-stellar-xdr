# Changelog

All notable changes to this project are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0](https://github.com/lightsail-network/py-stellar-xdr/compare/v0.2.1...v0.3.0) - 2026-11-30

This release writes `BinaryFuseFilterType` in JSON as SEP-51 specifies, which changes
its three names, and is stricter about the arguments of constructors and of
`decode_stream`. The XDR definitions are still those of protocol 30, and binary XDR is
unchanged.

### Breaking Changes

- The JSON names of `BinaryFuseFilterType` are `8_bit`, `16_bit` and `32_bit`, as SEP-51
  specifies: the prefix its members share is stripped, and nothing is put in its place.
  They were `b8_bit`, `b16_bit` and `b32_bit`, as rs-stellar-xdr 30.0.0 writes them, and
  those are no longer read. rs-stellar-xdr writes the new names after 30.0.0
  ([stellar/rs-stellar-xdr#639](https://github.com/stellar/rs-stellar-xdr/pull/639));
  its 30.0.0 doesn't read them. The enum is the type of one field,
  `SerializedBinaryFuseFilter.type` ([#33](https://github.com/lightsail-network/py-stellar-xdr/pull/33))

### Bug Fixes

- A field that holds an array refuses a `memoryview` and a `collections.UserString`, as
  it refuses `bytes`, `bytearray` and `str`: an empty one was taken for an empty array
  ([#26](https://github.com/lightsail-network/py-stellar-xdr/pull/26))
- An array of the wrong length is refused before its items are read and checked. A
  sequence far too long, such as a long `range`, was copied first, and a fixed-length
  array of the wrong length was reported as a wrong item if it had one ([#27](https://github.com/lightsail-network/py-stellar-xdr/pull/27))
- Errors from reading JSON stay short whatever the input: a message names the first
  three unknown keys of an object and counts the others, and quotes the start of a long
  string without copying all of it ([#28](https://github.com/lightsail-network/py-stellar-xdr/pull/28))
- `decode_stream` raises `TypeError` for a value given in place of its type:
  `decode_stream(Price(1, 2), data)` decoded prices ([#29](https://github.com/lightsail-network/py-stellar-xdr/pull/29))
- Tracebacks, logs and pickles name the errors as they are imported, such as
  `stellar_xdr.XdrDecodeError`, not by their private module, as in
  `stellar_xdr._runtime._errors.XdrDecodeError`. A log filter or a monitoring rule that
  matches the old name needs the new one; errors pickled by 0.2 still load ([#32](https://github.com/lightsail-network/py-stellar-xdr/pull/32))

### Documentation

- The guide explains how Python's recursion limit bounds the depth a value can have,
  whatever `max_depth` is, and what the typedefs that are type aliases lack ([#24](https://github.com/lightsail-network/py-stellar-xdr/pull/24))
- The guide says what a copy made by `replace` shares with the original: an array
  declared directly in a field may get a new tuple ([#31](https://github.com/lightsail-network/py-stellar-xdr/pull/31))

Changes to the code generator, the tests and CI are left out; the comparison linked
above has every commit.

## [0.2.1](https://github.com/lightsail-network/py-stellar-xdr/compare/v0.2.0...v0.2.1) - 2026-11-15

This release raises the default depth limit, which refused transactions that the network
admits, and lets type checkers catch more mistakes in code that uses the package.

### Features

- Type checkers check the fields given to `replace`, as they check a constructor's: a
  misspelled field or a value of the wrong type is an error before the code runs. This
  holds when the class of the value is known, so narrow a union, such as `SCVal.Any`,
  with `match` or `isinstance` first ([#20](https://github.com/lightsail-network/py-stellar-xdr/pull/20))

### Bug Fixes

- The default `max_depth` is 500 levels of recursive types, up from 200, which refused
  transactions that stellar-core admits, such as one whose authorization tree is nested
  199 levels. The deepest values the network admits decode, encode and convert to and
  from JSON within Python's default recursion limit ([#19](https://github.com/lightsail-network/py-stellar-xdr/pull/19))
- pyright rejects a call to a union namespace, such as `SCVal(SCValType.SCV_U32, u32=5)`,
  as mypy already did: a union's value is built from one of its arms, such as
  `SCVal.U32(5)` ([#18](https://github.com/lightsail-network/py-stellar-xdr/pull/18))

### Documentation

- The API reference no longer lists the inherited methods of `XdrArm`, `XdrBytes`,
  `XdrInt` and `XdrArray`, private ones included ([#21](https://github.com/lightsail-network/py-stellar-xdr/pull/21))

## [0.2.0](https://github.com/lightsail-network/py-stellar-xdr/compare/v0.1.0...v0.2.0) - 2026-11-13

This release settles much of the API before 1.0, so most of it changes code written for
0.1.0: each breaking change says what to do instead. The XDR definitions are still those
of protocol 30, and the JSON form of every value is unchanged.

### Breaking Changes

- Import every type from `stellar_xdr`. The modules of the `.x` files are private, such
  as `stellar_xdr._contract`, since upstream moves definitions between files ([#1](https://github.com/lightsail-network/py-stellar-xdr/pull/1))
- A typedef is a class that extends the type of its values: `Hash` and `ContractID`
  extend `bytes`, `SequenceNumber` extends `int`, `SCVec` extends `tuple`. Its values have
  the methods of every type, so `stellar_xdr.typedefs` is gone: call
  `xdr.LedgerEntryChanges.from_xdr_base64(...)` instead. Constructors still take the
  plain value, but a field of a typedef holds an instance of its class, so
  `type(value) is bytes` no longer holds for it; `isinstance` does ([#10](https://github.com/lightsail-network/py-stellar-xdr/pull/10))
- `AccountID` and `NodeID` are `PublicKey` itself, with its arms and its decoding.
  Annotate with `AccountID.Any` ([#10](https://github.com/lightsail-network/py-stellar-xdr/pull/10))
- `Uint32`, `Int32`, `Uint64` and `Int64` are type aliases, for annotations only: as other
  names for `int` they converted values, and `Uint32(1.9)` was `1`. Drop wrappers such as
  `Uint32(x)`, since a field takes the `int` itself. `typing.get_type_hints` gives the
  alias, whose `__value__` is `int`. On Python 3.11 the package now requires
  `typing-extensions` ([#15](https://github.com/lightsail-network/py-stellar-xdr/pull/15))
- Class names spell these words as the XDR type names do: `ID`, `IP`, `SCP`, `TTL`,
  `UDT`, `AlphaNum4`, `AlphaNum12`, `QuorumSet`, `TimePoint` and `TrustLine`. This
  renames 33 arm classes, such as `Asset.CreditAlphanum4` to `Asset.CreditAlphaNum4`,
  `LedgerKey.Ttl` to `LedgerKey.TTL`, `Memo.Id` to `Memo.ID` and `SCVal.Timepoint` to
  `SCVal.TimePoint`, and five types: `LedgerKeyTtl`, `PeerAddressIp` and the three
  `HashIDPreimage...Id` structs now end in `TTL`, `IP` and `ID` ([#12](https://github.com/lightsail-network/py-stellar-xdr/pull/12))
- Input nested more deeply than `max_depth` raises `XdrDepthError` when it is decoded
  from XDR or JSON too, not `XdrDecodeError` or `XdrJsonError`. Catch `XdrError` to
  reject untrusted input of any kind
- `decode_stream` takes the type by position only: `decode_stream(SCSpecEntry, data)`
  ([#11](https://github.com/lightsail-network/py-stellar-xdr/pull/11))
- Assigning to or deleting a field raises `AttributeError`, no longer its subclass
  `dataclasses.FrozenInstanceError`
- `stellar-strkey` 0.2 is required

### Features

- `stellar_xdr` exports the base classes of the generated types, for annotations and
  `isinstance` in code that handles values of more than one type: `XdrValue`, which
  every value is, and `XdrStruct`, `XdrArm`, `XdrEnum`, `XdrBytes`, `XdrInt` and
  `XdrArray`. The names of the fields of a struct or an arm are its class's
  `__match_args__`
- `encode_stream` encodes typedef values too, such as a `Hash`, and `decode_stream` takes
  a typedef class, such as `xdr.Hash` ([#10](https://github.com/lightsail-network/py-stellar-xdr/pull/10))
- A value is shown the way it is written: an arm with its value alone,
  `SCVal.U32(5)`, and an enum member by its name, `SCValType.SCV_U32`
- The guide explains how types are named, how to replace a field of a nested value and
  how to handle values of any type, and the API reference lists every typedef

### Bug Fixes

- Reading hex from JSON rejects a string longer than its type allows before reading it:
  hex for a million bytes, given for a 32-byte `Hash`, took about 117 MB before
- `replace` and `decode_stream` raise `TypeError` for an argument that isn't a value or a
  type of the package, rather than `AttributeError`
- The tests in the source distribution run: it shipped the code generator's tests
  without the generator, so pytest stopped while collecting them

Changes to the code generator, the tests and CI are left out; the comparison linked
above has every commit.

## [0.1.0](https://github.com/lightsail-network/py-stellar-xdr/releases/tag/v0.1.0) - 2026-11-10

### Features

- Add stellar-xdr, a typed library for the Stellar XDR of protocol 30, with binary XDR and SEP-51 XDR-JSON
