import json

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Initialise scene_json for legacy GHS label templates."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    from odoo.addons.chemdoc_studio.services import ghs_label_scene as scene_service
    Template = env["ghs.label.template"].sudo()
    for tpl in Template.search([]):
        if not tpl.scene_json:
            width, height = tpl._scene_size()
            scene = scene_service.default_scene(
                width or 100.0, height or 150.0, tpl._as_dict())
            tpl.with_context(chemdoc_label_skip_sync=True).write(
                {"scene_json": json.dumps(scene, ensure_ascii=False)})
        tpl._ensure_paperformat()
