#!/usr/bin/env bash
# One-time prerequisite for each EC2 instance: install and start the AWS CodeDeploy agent.
# Amazon Linux 2023. Run as root, e.g. from EC2 user data in your provisioning project:
#
#   sudo ./install-codedeploy-agent.sh [aws-region]
#
# The instance also needs an IAM instance profile that allows the agent to talk to CodeDeploy
# (managed policy AmazonEC2RoleforAWSCodeDeploy is the usual starting point) and outbound
# internet access (or VPC endpoints) to reach AWS, GitHub, and nodejs.org.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Please run as root (sudo)." >&2
  exit 1
fi

# Region: argument, else instance metadata (IMDSv2), else us-east-1
REGION="${1:-}"
if [[ -z "$REGION" ]]; then
  TOKEN="$(curl -fsS -X PUT http://169.254.169.254/latest/api/token \
    -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' || true)"
  if [[ -n "$TOKEN" ]]; then
    REGION="$(curl -fsS -H "X-aws-ec2-metadata-token: $TOKEN" \
      http://169.254.169.254/latest/meta-data/placement/region || true)"
  fi
fi
REGION="${REGION:-us-east-1}"

# The agent installer is a Ruby script; AL2023 needs ruby + wget.
dnf install -y ruby wget

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"

wget -q "https://aws-codedeploy-${REGION}.s3.${REGION}.amazonaws.com/latest/install"
chmod +x ./install
./install auto

systemctl enable --now codedeploy-agent
systemctl status codedeploy-agent --no-pager || true
echo "CodeDeploy agent installed (region: ${REGION})."
