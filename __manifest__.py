{
    'name': 'Partner Webhook API',
    'summary': 'Secure inbound webhook: partner sync, affiliate referral, invoice & commission pipeline',
    'description': 'Standalone extraction of affiliate webhook API logic from aslt_ext.',
    'author': 'NumDesk/Fahad',
    'website': 'http://www.numdesk.com',
    'category': 'Accounting',
    'version': '16.0.1.0.0',
    'depends': ['base', 'account', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'data/system_parameters.xml',
        'data/commission_levels_data.xml',
        'views/affiliate_referral_views.xml',
        'views/commission_views.xml',
    ],
    'installable': True,
    'application': False,
}
