from odoo.addons.web.controllers.home import Home


class GarmentLoginHome(Home):
    def _login_redirect(self, uid, redirect=None):
        return redirect or "/garment/app"
