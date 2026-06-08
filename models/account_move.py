from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    affiliate_email = fields.Char(string="Affiliate Email")
    affiliate_reference_key = fields.Char(string="Affiliate Reference Key")
    affiliate_referral_id = fields.Many2one(
        'affiliate.referral',
        string="Affiliate Referral",
    )
