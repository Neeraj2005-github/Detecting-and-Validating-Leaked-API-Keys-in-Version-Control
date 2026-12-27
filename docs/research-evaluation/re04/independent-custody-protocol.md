# Independent acceptance custody protocol

1. Obtain written role acceptance and authorized reviewer identity. Establish a custodian-owned account and private storage under a separate principal and workspace. Remove inherited development ACLs and shared sync. Limit restore and backup access to the approved custody group. Keep access and withdrawal logs.
2. Run the boundary check as custodian. On Windows audit effective share/root/file permissions and group inheritance. Under a separate developer principal verify that listing and reading a sentinel fail. Repeat for stored manifests and readonly backup replicas without revealing actual private filenames or material. A fresh directory under the same unrestricted principal is insufficient.
3. Author new acceptance fixture recipes, source lineages and oracle design independently. Reserve Git scopes and lifecycle faults, including explicit UNKNOWN, UNSUPPORTED and BLOCKED cases. Keep seeds, IDs, signed hidden oracle, source material, and output join keys private. Independently check raw credential, normalized template and family overlap against development inside custody. Return an aggregate overlap assessment by class and a blinded eligibility decision.
4. Publish only the strict public receipt fields. Use a workload commitment that binds an independently retained canonical manifest with a random custodian-held nonce. Record the signed private attestation, release identifier, protocol digest, creation metadata and effective-access result in custody. Do not publish reserved fixture identities, counts before approval, seed values, raw observations or labels. 
5. Receive a frozen executable, model/protocol digest and approved configuration after development. Run once under declared offline resource controls. Publish a redacted aggregate with adjudication, scope exclusions and full independent provenance after review. Any change after unblinding requires a versioned protocol deviation and new independent workloads where needed.

```powershell
python -m backend.research.custody_re04 boundary <shared-development-root> <private-custodian-root>
python -m backend.research.custody_re04 receipt <public-receipt.json>
```

The checker rejects same, nested and resolved-alias custody roots and forbidden receipt fields. POSIX checks require the operator to own a directory with owner-only permission bits. On Windows a repository-independent directory is necessary and effective ACL evidence remains mandatory. The development freeze rejects independent experiment registration through the catalog entry point and still requires authorization for training export. A SQLite file readable directly by a principal is within that principal's boundary. [Current status](independent-custody-status.md)
