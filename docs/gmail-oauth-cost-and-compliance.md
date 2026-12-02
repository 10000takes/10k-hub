# Gmail OAuth requirements for internal use

**Policy review, December 2, 2026.** The published internal-use exception covers OAuth verification and the third-party assessment requirement while the app is used exclusively within the owning Workspace organization.

## What Google currently requires

- The local sync uses `https://www.googleapis.com/auth/gmail.metadata`, which Google classifies as **restricted**. It is narrower than `gmail.readonly` and permits message IDs, labels, and selected headers using `messages.list` and `messages.get?format=metadata`; the metadata scope does not allow the `q` search parameter. Gmail's dedicated drafts resource is not used; drafts are identified from the `DRAFT` message label. See [Gmail API scope classifications](https://developers.google.com/workspace/gmail/api/auth/scopes), [messages.list](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list), and [messages.get](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get).
- Google currently lists internal-use apps as an exception to OAuth verification when the app is used only within the same Google Workspace/Cloud Identity organization, the Google Cloud project is owned by that organization, and the consent screen is configured as Internal. This is not an automatic exemption merely because we call the integration private. Workspace admin approval may still be needed. See [Google's verification exceptions](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification#internal_use_only) and [when verification is not needed](https://support.google.com/cloud/answer/13464323).
- Google's API Services User Data Policy exempts apps used only within their own domain from the additional requirements for restricted scopes. The same section includes annual third-party security assessments under secure data handling. The Workspace policy repeats the organization-only exception. Read together with the general guidance for server access to restricted data, these policies support applying the exception to the internal Cloudflare Worker and D1 deployment. [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy#additional-requirements-for-specific-api-scopes) · [Workspace user data and developer policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy#google_user_data_and_developer_policy) · [General assessment guidance](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification#security_assessment).

## Production eligibility

- Prior Google Cloud Console captures show the **10K Hub Gmail Workspace** project under the `10ktakesmn.com` organization with **Audience → Internal**. The Production Worker configuration uses the client shown in that project and connects to `partnerships@10ktakesmn.com` with `gmail.metadata`.
- Keep access to the Gmail-backed CRM features, including the ChatGPT Business connector, limited to members of the same organization. Workspace app access controls and Google's base requirements for privacy disclosures and secure handling still apply.
- This determination uses Google's published policy, the existing console captures, and the Worker configuration. Recheck eligibility if the audience or access to Gmail data expands outside the organization, or if Google sends a project-specific assessment notice.

## Lower-scope alternative and limitation

Google exposes Gmail add-on-only scopes that can reveal the current message during an add-on interaction, but those do not provide the scheduled mailbox polling, historical reconciliation, and reply tracking requested here. They are not a functional substitute for this integration. A service account also does not avoid the issue: Gmail is user mailbox data, not service-owned data, and domain-wide delegation adds administrator-level scope access.

## Phase 2 security design if authorized

- OAuth authorization code flow for the approved mailbox, with state/CSRF protections and offline access; no client-side tokens.
- OAuth client secret and data-encryption key held as Cloudflare Worker secrets. Refresh credentials encrypted before D1 storage; access tokens held only transiently in Worker memory.
- Because `gmail.metadata` does not support Gmail's `q` parameter, initial reconciliation pages message IDs and examines selected headers. The implementation stores only CRM-linked messages and discards unmatched messages; later changes use Gmail history IDs. It does not read or store bodies or attachments.
- Persist Gmail message/thread IDs, labels, selected headers, and limited CRM linkage. Drafts are tracked from the `DRAFT` label on their message, without calling the broader-scope Gmail Drafts resource. Ensure disconnect controls.
