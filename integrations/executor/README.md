# Attach a PDF through the private Fin agent API

The web app already supports **Add file** on a transaction. The CLI can also
attach to an exact existing ledger entry:

```sh
uv run fin receipt /path/to/receipt.pdf --txn TRANSACTION_ID --dry-run
uv run fin receipt /path/to/receipt.pdf --txn TRANSACTION_ID
```

The standalone export does not include any private agent server, account
configuration or Executor app. To add the operation to an existing deployment:

1. Under the existing private agent API's `/api` router, mount the optional
   attachment router using the same write authorization dependency used for
   booking expenses. If the gateway has a route allowlist, allow only this POST
   under the existing write scope. Do not mount it on a public origin.

   ```python
   from fin.agent_attachments import router as attachment_router

   api.include_router(attachment_router(require_write))
   ```

2. In the private Executor app, import `mutation`, `object`, `string` from
   `apps` and `always` from `apps/operations/approval`. Add the following tool
   to the existing Fin router. `call` is the app's authenticated JSON client;
   adapt its signature if needed. Keep approval enabled.

   ```ts
   attach_receipt: mutation({
     title: "Attach a PDF receipt",
     description: "Attach one PDF to an existing Fin transaction. Do not create a transaction. Fin may use the attachment when estimating VAT.",
     input: object({
       id: string({ minLength: 1 }),
       pdf_base64: string({ minLength: 1 }),
     }),
     approval: always(),
   }, async (ctx, { id, pdf_base64 }) => {
     if (id.length > 500 || pdf_base64.length > 699052) {
       throw new Error("Transaction ID or PDF exceeds its size limit");
     }
     // Keep the PDF out of debug logs and tool results.
     return call(ctx, "POST", `/api/transactions/${encodeURIComponent(id)}/attachment`, {}, {
       pdf_base64,
     });
   }),
   ```

3. Redeploy the private server and connector. Use a synthetic PDF to verify that
   the authenticated POST returns the existing transaction ID and document
   list, that a retry does not add a duplicate, and that unauthorized requests
   cannot attach anything. Then select the real transaction by its exact ID,
   review the action, and verify its document list. For files over 512 KiB or
   clients that cannot pass the bytes privately, use the existing web or CLI
   attachment path. Never post receipts, account settings or tokens to GitHub.

This operation uses Fin's existing attachment behavior: an attached document can
remove the missing-invoice VAT block for an already deductible transaction.
Review the tax estimate separately, particularly when invoice and bank amounts
differ (for example, because of credits or a tip).
