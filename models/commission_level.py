from odoo import models, fields, api
from odoo.exceptions import ValidationError

class CommissionLevel(models.Model):
    _name = 'commission.level'
    _description = 'Commission Level'
    _order = 'level asc'

    level = fields.Integer('Level', required=True, help="Commission level (1, 2, 3)")
    percentage = fields.Float('Percentage', required=True, digits=(5, 2), help="Commission percentage")
    description = fields.Text('Description', help="Description of this commission level")
    is_active = fields.Boolean('Active', default=True, help="Whether this commission level is active")
    min_referrals = fields.Integer('Minimum Referrals', default=0, help="Minimum referrals required for this level")
    max_referrals = fields.Integer('Maximum Referrals', default=999, help="Maximum referrals for this level")
    
    # Relationships
    commission_records = fields.One2many('commission.record', 'level_id', string="Commission Records")

    @api.constrains('level')
    def _check_level_unique(self):
        for record in self:
            if self.search_count([('level', '=', record.level)]) > 1:
                raise ValidationError(f"Level {record.level} already exists!")

    @api.constrains('percentage')
    def _check_percentage_range(self):
        for record in self:
            if record.percentage < 0 or record.percentage > 100:
                raise ValidationError("Percentage must be between 0 and 100!")

    @api.constrains('min_referrals', 'max_referrals')
    def _check_referral_range(self):
        for record in self:
            if record.min_referrals > record.max_referrals:
                raise ValidationError("Minimum referrals cannot be greater than maximum referrals!")

    def name_get(self):
        result = []
        for record in self:
            name = f"Level {record.level} - {record.percentage}%"
            result.append((record.id, name))
        return result

    @api.model
    def get_active_levels(self):
        """Get all active commission levels ordered by level"""
        return self.search([('is_active', '=', True)], order='level asc')

    @api.model
    def get_commission_rate(self, level):
        """Get commission rate for a specific level"""
        commission_level = self.search([('level', '=', level), ('is_active', '=', True)], limit=1)
        return commission_level.percentage if commission_level else 0.0
