# Security policy

claimledger is an offline, zero-dependency checker: it reads a Markdown
document and a JSON ledger, and writes only when you run `init` or `bind`
(atomically, via temp file + rename). It makes no network calls.

If you find a way for a crafted ledger or document to make the gate pass
when it should fail (marker bypass, hash confusion, parser differential),
that is a security issue for this project — please open a GitHub issue with
a minimal reproduction. There is no private disclosure channel yet; the
project is alpha.
