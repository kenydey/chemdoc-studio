# Batch 2.5: import bundled OEL/DNEL/PNEC/transport datasets on upgrade
# (post_init_hook only runs on fresh install).
from odoo import SUPERUSER_ID, api

from odoo.addons.chemdoc_studio.hooks import import_retrieval_data


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    import_retrieval_data(env)
