from odoo import http, fields
from odoo.http import request
import json
import logging
from datetime import datetime
import hmac
import hashlib
import base64

_logger = logging.getLogger(__name__)

class AffiliateWebhookController(http.Controller):
    
    def _get_shared_secret(self) -> str:
        """Read shared secret from system parameters (Settings > Technical > System Parameters)."""
        icp = request.env['ir.config_parameter'].sudo()
        return icp.get_param('aslt.webhook_secret', default='') or ''

    def _verify_signature(self, raw_body: bytes) -> bool:
        """Verify HMAC-SHA256 signature sent by client.
        Accepts either 'X-Odoo-Signature' (base64 of raw digest) or 'X-Hub-Signature-256'
        formatted as 'sha256=<hex>'.
        """
        secret = self._get_shared_secret()
        if not secret:
            _logger.warning('Webhook secret not configured (aslt.webhook_secret)')
            return False

        headers = request.httprequest.headers
        sig_b64 = headers.get('X-Odoo-Signature')
        sig_hub = headers.get('X-Hub-Signature-256')

        mac = hmac.new(secret.encode('utf-8'), raw_body, hashlib.sha256)
        raw_digest = mac.digest()
        calc_b64 = base64.b64encode(raw_digest).decode('utf-8')
        calc_hex = mac.hexdigest()

        if sig_b64 and hmac.compare_digest(sig_b64, calc_b64):
            return True
        if sig_hub and sig_hub.startswith('sha256=') and hmac.compare_digest(sig_hub.split('=', 1)[1], calc_hex):
            return True

        _logger.warning('Invalid webhook signature')
        return False

    @http.route('/affiliate/webhook/invoice', type='http', auth='public', csrf=False, methods=['POST'])
    def invoice_webhook(self, **kwargs):
        """
        Webhook endpoint to receive invoice data from Node.js affiliate system
        Expected payload:
        {
            "invoice": {
                "partner_email": "customer@example.com",
                "amount": 1000.00,
                "currency": "AED",
                "description": "Service payment"
            },
            "affiliate": {
                "reference_key": "JOHN2024",
                "email": "john@example.com",
                "name": "John Doe"
            }
        }
        """
        try:
            # Basic request validations
            content_type = request.httprequest.headers.get('Content-Type', '')
            if 'application/json' not in content_type:
                return json.dumps({'status': 'error', 'message': 'Unsupported Content-Type. Use application/json'})

            raw_body = request.httprequest.data or b''
            # Limit payload size to 50KB
            if len(raw_body) > 50 * 1024:
                return json.dumps({'status': 'error', 'message': 'Payload too large'})

            # Verify HMAC signature
            if not self._verify_signature(raw_body):
                return json.dumps({'status': 'error', 'message': 'Unauthorized: invalid signature'})

            # Get JSON data from HTTP request
            data = json.loads(raw_body.decode('utf-8'))
            _logger.info(f"Received webhook data: {data}")
            
            # Validate required data
            if not data.get('invoice') or not data.get('affiliate'):
                return json.dumps({'status': 'error', 'message': 'Missing required data: invoice and affiliate'})
            
            invoice_data = data.get('invoice')
            affiliate_data = data.get('affiliate')
            
            # Process affiliate referral
            referral = self._process_affiliate_referral(affiliate_data)
            
            # Create or find customer
            partner = self._process_customer(invoice_data.get('partner_email'))
            
            # Create invoice with affiliate data
            invoice = self._create_invoice_with_affiliate(invoice_data, partner, referral)
            
            # Create commission records
            commission_records = self._create_commission_records(invoice, referral)
            
            return json.dumps({
                'status': 'success', 
                'invoice_id': invoice.id,
                'affiliate_id': referral.id,
                'commission_records': [cr.id for cr in commission_records]
            })
            
        except Exception as e:
            _logger.error(f"Webhook error: {str(e)}")
            return json.dumps({'status': 'error', 'message': str(e)})
    
    def _process_affiliate_referral(self, affiliate_data):
        """Find or create affiliate referral"""
        reference_key = affiliate_data.get('reference_key')
        if not reference_key:
            raise ValueError("Reference key is required")
        
        # Find existing referral
        referral = request.env['affiliate.referral'].search([
            ('reference_key', '=', reference_key)
        ], limit=1)
        
        if not referral:
            # Create new referral
            referral = request.env['affiliate.referral'].create({
                'name': affiliate_data.get('name', 'Unknown'),
                'email': affiliate_data.get('email', ''),
                'reference_key': reference_key,
                'status': 'converted'
            })
            _logger.info(f"Created new affiliate referral: {referral.id}")
        else:
            # Update existing referral status if needed
            if referral.status != 'converted':
                referral.status = 'converted'
                referral.converted_at = fields.Datetime.now()
            _logger.info(f"Found existing affiliate referral: {referral.id}")
        
        return referral
    
    def _process_customer(self, customer_email):
        """Find or create customer"""
        if not customer_email:
            raise ValueError("Customer email is required")
        
        # Find existing customer
        partner = request.env['res.partner'].search([
            ('email', '=', customer_email)
        ], limit=1)
        
        if not partner:
            # Create new customer
            partner = request.env['res.partner'].create({
                'name': customer_email.split('@')[0].title(),
                'email': customer_email,
                'is_company': False,
                'customer_rank': 1
            })
            _logger.info(f"Created new customer: {partner.id}")
        else:
            _logger.info(f"Found existing customer: {partner.id}")
        
        return partner
    
    def _create_invoice_with_affiliate(self, invoice_data, partner, referral):
        """Create invoice with affiliate data"""
        # Get default journal for customer invoices
        journal = request.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', request.env.company.id)
        ], limit=1)
        
        if not journal:
            raise ValueError("No sales journal found")
        
        # Create invoice
        invoice = request.env['account.move'].create({
            'partner_id': partner.id,
            'move_type': 'out_invoice',
            'journal_id': journal.id,
            'invoice_date': fields.Date.today(),
            'invoice_date_due': fields.Date.today(),
            'affiliate_email': referral.email,
            'affiliate_reference_key': referral.reference_key,
            'affiliate_referral_id': referral.id,
            'state': 'draft'
        })
        
        # Add invoice line with 15% discount
        if invoice_data.get('amount'):
            invoice.write({
                'invoice_line_ids': [(0, 0, {
                    'name': invoice_data.get('description', 'Service'),
                    'quantity': 1,
                    'price_unit': invoice_data.get('amount', 0),
                    'discount': 15.0,  # Apply 15% discount
                    'account_id': journal.default_account_id.id,
                })]
            })
        
        # Confirm invoice
        invoice.action_post()
        
        _logger.info(f"Created invoice: {invoice.id}")
        return invoice
    
    def _create_commission_records(self, invoice, referral):
        """Create commission records for the invoice"""
        # Get commission level 1 (15%)
        level1 = request.env['commission.level'].search([('level', '=', 1)], limit=1)
        
        if not level1:
            _logger.warning("No commission level 1 found")
            return []
        
        # Create commission record
        commission_record = request.env['commission.record'].create({
            'affiliate_id': referral.id,
            'invoice_id': invoice.id,
            'level_id': level1.id,
            'amount': round(invoice.amount_total * (level1.percentage / 100), 2),
            'status': 'pending'
        })
        
        _logger.info(f"Created commission record: {commission_record.id}")
        return [commission_record]
    
    @http.route('/affiliate/webhook/status', type='http', auth='public', methods=['GET'])
    def webhook_status(self, **kwargs):
        """Health check endpoint for webhook"""
        return json.dumps({
            'status': 'ok',
            'timestamp': datetime.now().isoformat(),
            'message': 'Affiliate webhook is running'
        })
    
    @http.route('/affiliate/webhook/test', type='http', auth='public', methods=['GET', 'POST'])
    def webhook_test(self, **kwargs):
        """Simple test endpoint"""
        return json.dumps({
            'status': 'ok',
            'message': 'Webhook controller is working',
            'method': request.httprequest.method,
            'timestamp': datetime.now().isoformat()
        })
    
    @http.route('/affiliate/api/commissions/<int:affiliate_id>', type='http', auth='user', methods=['GET'])
    def get_affiliate_commissions(self, affiliate_id, **kwargs):
        """Get commission data for an affiliate"""
        try:
            affiliate = request.env['affiliate.referral'].browse(affiliate_id)
            if not affiliate.exists():
                return json.dumps({'error': 'Affiliate not found'})
            
            commissions = request.env['commission.record'].search([
                ('affiliate_id', '=', affiliate_id)
            ])
            
            commission_data = []
            for comm in commissions:
                commission_data.append({
                    'id': comm.id,
                    'level': comm.level,
                    'amount': comm.amount,
                    'rate': comm.rate,
                    'status': comm.status,
                    'invoice_id': comm.invoice_id.id,
                    'created_at': comm.created_at.isoformat() if comm.created_at else None
                })
            
            return json.dumps({
                'affiliate_id': affiliate_id,
                'affiliate_name': affiliate.name,
                'total_commissions': sum(comm.amount for comm in commissions),
                'commissions': commission_data
            })
            
        except Exception as e:
            _logger.error(f"API error: {str(e)}")
            return json.dumps({'error': str(e)})
