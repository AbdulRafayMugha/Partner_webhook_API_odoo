from odoo import models, fields, api
from odoo.exceptions import ValidationError

class CommissionRecord(models.Model):
    _name = 'commission.record'
    _description = 'Commission Record'
    _order = 'create_date desc'

    affiliate_id = fields.Many2one('affiliate.referral', string="Affiliate", required=True, ondelete='cascade')
    invoice_id = fields.Many2one('account.move', string="Invoice", required=True, ondelete='cascade')
    level_id = fields.Many2one('commission.level', string="Commission Level", required=True)
    level = fields.Integer('Level', related='level_id.level', store=True, readonly=True)
    amount = fields.Float('Commission Amount', required=True, digits=(10, 2))
    rate = fields.Float('Commission Rate (%)', related='level_id.percentage', store=True, readonly=True)
    status = fields.Selection([
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled')
    ], default='pending', required=True, string="Status")
    
    # Payment tracking
    paid_at = fields.Datetime('Paid At', readonly=True)
    paid_by = fields.Many2one('res.users', string="Paid By", readonly=True)
    payment_reference = fields.Char('Payment Reference', help="Reference number for payment")
    
    # Audit fields
    created_at = fields.Datetime('Created At', default=fields.Datetime.now, readonly=True)
    updated_at = fields.Datetime('Updated At', default=fields.Datetime.now, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to set updated_at on all records in the batch"""
        now = fields.Datetime.now()
        for vals in vals_list:
            vals['updated_at'] = now
        return super().create(vals_list)

    def write(self, vals):
        """Override write to set updated_at"""
        vals['updated_at'] = fields.Datetime.now()
        return super().write(vals)

    @api.constrains('amount')
    def _check_amount_positive(self):
        for record in self:
            if record.amount < 0:
                raise ValidationError("Commission amount cannot be negative!")

    def action_approve(self):
        """Approve commission for payment"""
        for record in self:
            if record.status == 'pending':
                record.status = 'approved'

    def action_pay(self):
        """Mark commission as paid"""
        for record in self:
            if record.status == 'approved':
                record.status = 'paid'
                record.paid_at = fields.Datetime.now()
                record.paid_by = self.env.user.id

    def action_cancel(self):
        """Cancel commission"""
        for record in self:
            if record.status in ['pending', 'approved']:
                record.status = 'cancelled'

    def action_reset_to_pending(self):
        """Reset commission to pending status"""
        for record in self:
            if record.status == 'cancelled':
                record.status = 'pending'
                record.paid_at = False
                record.paid_by = False
                record.payment_reference = False

    @api.model
    def create_multilevel_commissions(self, invoice, base_affiliate, invoice_amount, max_levels=3):
        """Create up to 3-level commissions walking the upline from base_affiliate.
        Level 1 = base_affiliate, Level 2 = sponsor, Level 3 = sponsor's sponsor.
        Uses active commission.level rates for level 1..N.
        """
        if not invoice or not base_affiliate:
            return []

        CommissionLevel = self.env['commission.level']
        levels = CommissionLevel.get_active_levels()
        # Pre-index by level number for quick lookup
        level_by_num = {lvl.level: lvl for lvl in levels}

        affiliates = base_affiliate.get_uplines(max_levels=max_levels)
        created = []

        # Use the actual confirmed net amount from the invoice record to ensure
        # commissions are calculated on money the company actually received,
        # not on any pre-discount or raw webhook amount.
        net_amount = invoice.amount_untaxed

        for idx, affiliate in enumerate(affiliates, start=1):
            level_cfg = level_by_num.get(idx)
            if not level_cfg:
                continue
            commission_amount = round((net_amount * level_cfg.percentage) / 100.0, 2)
            rec = self.create({
                'affiliate_id': affiliate.id,
                'invoice_id': invoice.id,
                'level_id': level_cfg.id,
                'amount': commission_amount,
                'status': 'pending',
            })
            created.append(rec)

        return created

    @api.depends('affiliate_id.name', 'level', 'amount')
    def _compute_display_name(self):
        for record in self:
            affiliate_name = record.affiliate_id.name or 'New'
            record.display_name = f"{affiliate_name} - Level {record.level} - {record.amount}"