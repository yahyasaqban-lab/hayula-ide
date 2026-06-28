#!/usr/bin/env python3
"""
Hayula IDE — Apply branding to product.json
Usage: python3 apply-branding.py <path-to-vscode-source>
"""
import json, sys, os

def apply(source_dir):
    product_json = os.path.join(source_dir, 'product.json')
    with open(product_json, 'r') as f:
        d = json.load(f)

    d['nameShort'] = 'Hayula IDE'
    d['nameLong'] = 'Hayula IDE — AI-Powered Coding Environment'
    d['applicationName'] = 'hayula-ide'
    d['dataFolderName'] = '.hayula-ide'
    d['win32MutexName'] = 'HayulaIDE'
    d['licenseUrl'] = 'https://hayula.xyz/license'
    d['extensionsGallery'] = {'serviceUrl': '', 'cacheUrl': '', 'itemUrl': ''}
    d['linkProtectionTrustedDomains'] = ['https://hayula.xyz', 'https://git.hayula.xyz']

    with open(product_json, 'w') as f:
        json.dump(d, f, indent='\t')
        f.write('\n')

    print(f'✅ {product_json} branded as Hayula IDE')
    return 0

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('Usage: python3 apply-branding.py <vscode-source-dir>')
        sys.exit(1)
    sys.exit(apply(sys.argv[1]))
