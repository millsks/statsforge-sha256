# Entitlements

Each user's claim lists their role in each team. By default an entry looks like `statsforge:retail-banking:fraud-analytics:reader`. Every entry starts with a common prefix, and entries without it are ignored. Change the prefix and pattern to match your IdP:

```toml
[oidc]
entitlements_claim = "entitlements"
entitlements_pattern = "APP_SF_{organization}_{team}_{role}"
```

If your names don't contain the team and role, list them instead:

```toml
[oidc.entitlement_names]
"CN=APP-FRAUD-RO,OU=Groups" = "retail-banking/fraud-analytics:reader"
"CN=APP-FRAUD-RW,OU=Groups" = "retail-banking/fraud-analytics:member"
```

Organization, team and role names must be lowercase for the pattern to match. List uppercase names individually.

Someone with both roles in a team gets the higher one. Anything that doesn't match gives no access.

## What to ask your IdP team

- Send the claim in the userinfo response. Statsforge reads it there, not from the ID token.
- Return only the entitlements with the Statsforge prefix, to keep responses small.
- Look groups up fresh for each userinfo request. If the IdP returns a copy saved at sign-in, removing someone from a team won't take effect until they sign in again.
