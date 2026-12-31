#!/bin/bash
# Generate self-signed SSL certificates for development/demo
cd "$(dirname "$0")" && mkdir -p certs
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout certs/selfsigned.key \
  -out certs/selfsigned.crt \
  -subj "/C=US/ST=Local/L=Local/O=DataTrust/CN=localhost"
echo "Self-signed certificates generated in certs/"
