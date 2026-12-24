from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Full TDS sections for existing documents
    docs = env["tds.document"].sudo().search([])
    for doc in docs:
        if not doc.section_ids:
            doc._ensure_sections()
    # Import newly bundled OEL/ACGIH rows (idempotent, keeps manual edits)
    from odoo.addons.chemdoc_studio.hooks import import_retrieval_data
    import_retrieval_data(env)
    env["chemdoc.access.role"].sudo()._sync_all()
