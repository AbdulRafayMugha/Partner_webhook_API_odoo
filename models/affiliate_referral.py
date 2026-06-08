from odoo import models, fields, api
from odoo.exceptions import ValidationError

class AffiliateReferral(models.Model):
    _name = 'affiliate.referral'
    _description = 'Affiliate Referral'
    _rec_name = 'reference_key'

    name = fields.Char('Affiliate Name', required=True)
    email = fields.Char('Email', required=True)
    reference_key = fields.Char('Reference Key', required=True, index=True)
    phone_number = fields.Char('Phone Number')
    sponsor_id = fields.Many2one('affiliate.referral', string='Sponsor (Upline)', index=True)
    child_ids = fields.One2many('affiliate.referral', 'sponsor_id', string='Downlines')
    
    status = fields.Selection([
        ('invited', 'Invited'),
        ('confirmed', 'Confirmed'),
        ('converted', 'Converted'),
        ('expired', 'Expired')
    ], default='invited')
    
    invited_at = fields.Datetime('Invited At', default=fields.Datetime.now)
    converted_at = fields.Datetime('Converted At')
    conversion_value = fields.Float('Conversion Value')
    commission_amount = fields.Float('Commission Amount', compute='_compute_commission')

    # Link back to invoices
    invoice_ids = fields.One2many('account.move', 'affiliate_referral_id', string="Invoices")

    @api.depends('conversion_value')
    def _compute_commission(self):
        for record in self:
            record.commission_amount = record.conversion_value * 0.15  # 15% commission

    @api.constrains('reference_key')
    def _check_reference_key_unique(self):
        for record in self:
            if self.search_count([('reference_key', '=', record.reference_key)]) > 1:
                raise ValidationError("Reference Key must be unique!")

    @api.constrains('email')
    def _check_email_format(self):
        for record in self:
            if record.email and '@' not in record.email:
                raise ValidationError("Please enter a valid email address!")

    def action_mark_converted(self):
        """Mark referral as converted and update conversion value"""
        for record in self:
            record.status = 'converted'
            record.converted_at = fields.Datetime.now()
            # Calculate conversion value from related invoices
            total_invoices = sum(record.invoice_ids.mapped('amount_total'))
            record.conversion_value = total_invoices

    def get_uplines(self, max_levels=3):
        """Return list of uplines up to max_levels, starting from self as level 1.
        Example: [level1_self, level2_sponsor, level3_sponsor_of_sponsor]
        """
        result = []
        current = self
        for _ in range(max_levels):
            if not current:
                break
            result.append(current)
            current = current.sponsor_id
        return result
