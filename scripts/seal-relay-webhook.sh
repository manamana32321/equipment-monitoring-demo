#!/usr/bin/env bash
# Seal the bot's wake-up webhook URL for the Discord relay without echoing it.
# Usage: scripts/seal-relay-webhook.sh   (paste the URL when asked; input is hidden)
set -euo pipefail
cd "$(dirname "$0")/.."
read -rsp "Webhook URL (hidden): " URL; echo
[ -n "$URL" ] || { echo "empty" >&2; exit 1; }
ENC=$(printf %s "$URL" | KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config-json}" \
  kubeseal --raw --namespace=scrubber-demo --name=scrubber-demo-discord-relay-webhook)
cat > k8s/discord-relay-webhook-sealedsecret.yaml <<YAML
# Bot wake-up webhook URL for the Discord relay. Sealed for namespace scrubber-demo.
apiVersion: bitnami.com/v1alpha1
kind: SealedSecret
metadata:
  name: scrubber-demo-discord-relay-webhook
  namespace: scrubber-demo
spec:
  encryptedData:
    url: $ENC
  template:
    metadata:
      name: scrubber-demo-discord-relay-webhook
      namespace: scrubber-demo
    type: Opaque
YAML
echo "wrote k8s/discord-relay-webhook-sealedsecret.yaml"
