## MODIFIED Requirements

### Requirement: Directory key ownership

People SHALL support multiple ordinary single-line OpenSSH public keys recognized by the local OpenSSH implementation, without an application-level key-type or bit-count allowlist. Registration SHALL keep canonical key text, SHA-256 fingerprint, stable ID, optional device note and activation times. Fingerprints SHALL have only one owner instance-wide.

#### Scenario: Paste an ordinary OpenSSH public key
- **WHEN** a person registers a single line of plain `.pub` text that local OpenSSH recognizes, including a supported RSA, Ed25519 or ECDSA key
- **THEN** registration accepts the text without requiring a file upload and excludes its comment from the stored key
- **AND** the same key with differing spaces or comments is identified by the same fingerprint

#### Scenario: Invalid or retained keys
- **WHEN** a private key, certificate, option-prefixed, multiline or malformed key is submitted
- **THEN** registration rejects it without echoing the input
- **WHEN** another person registers a fingerprint after the original owner disabled it or was deleted while any related authority remains unresolved
- **THEN** the request fails until ownership can be released after all relevant endpoints are confirmed removed

### Requirement: Restricted Linux OpenSSH writes

Wattline SHALL use only its pinned host key and dedicated identity, ignoring user configuration and agents. The fixed target account's restricted forced command SHALL serialize writes, modify only the dedicated platform authorization file atomically, preserve other lines, and read back the granted key.

#### Scenario: Deliver a recognized plain key
- **WHEN** a confirmed ordinary public key is also recognized by the target OpenSSH implementation
- **THEN** the helper accepts the same canonical key and uses the same fingerprint convention for the write and read-back
- **AND** registration and provisioning do not modify the target's SSH authentication policy or enable RSA/SHA-1

#### Scenario: Existing or malformed authorization
- **WHEN** the requested fingerprint exists in the operator's authorization file, including lines with quoted options
- **THEN** the system records external authority and does not append or relax the key
- **AND** if the platform file also contains the key its state remains visible
- **WHEN** the helper cannot safely parse or check a configured authorization source
- **THEN** it refuses the write
