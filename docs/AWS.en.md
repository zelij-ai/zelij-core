# Zelij Core on AWS (EC2 instance)

[Français](AWS.md)

This guide installs the office on an Amazon Linux 2023 EC2 instance, over https, with an address that does not change and sign-in links sent by e-mail. It complements [docs/INSTALLATION.en.md](INSTALLATION.en.md) and does not replace it: office configuration, backups and updates are described there once and for all.

It comes from a real installation on an instance with 1 GB of memory. Everything that had to be done by hand that day is here, in order.

In the commands, replace what is in capitals: `SG_ID` (security group), `INSTANCE_ID`, `REGION` (for example `eu-north-1`), `YOUR_IP`. The `aws` commands run from your workstation or from CloudShell, not from the instance; the AWS console does the same with a mouse.

## 1. What you need

| Need | Note |
|---|---|
| An Amazon Linux 2023 EC2 instance, x86_64 or arm64 | 2 GB of memory is comfortable (`t3.small`). With 1 GB (`t3.micro`), the office runs provided there is a swap file: the script in chapter 4 creates it |
| Disk | The default 8 GB of the Amazon Linux 2023 image is enough to start (office, database, Caddy, a static site). Plan for more at launch if you keep backups on the machine for long |
| A domain name | An `A` record to the instance's address (chapter 3) |
| A model key | As everywhere else: see docs/INSTALLATION.en.md, chapter 3 |

Keep the instance metadata on IMDSv2 required, the default on recent instances: the office does not need it.

Recent free-tier AWS accounts open a single region and not every service. Before following chapters 3 and 6, check in the console that Elastic IP addresses and Amazon SES are offered to your account.

## 2. Open the ports

The office over https needs two ports open to everyone: 80, for certificate issuance and the redirect, and 443. Port 22 opens to your address only.

```bash
aws ec2 authorize-security-group-ingress --region REGION --group-id SG_ID --protocol tcp --port 80 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --region REGION --group-id SG_ID --protocol tcp --port 443 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --region REGION --group-id SG_ID --protocol tcp --port 22 --cidr YOUR_IP/32
```

Do not open port 8000: behind Caddy, it is no longer published on the machine.

Your workstation's address changes with the network (office, home, tethering). When it does, SSH stops getting through while the office still answers: update the port 22 rule with the new address.

## 3. An address that does not change

The public address of an EC2 instance changes on every stop followed by a start. The domain then no longer points to the machine, the certificate stops renewing and sign-in links lead elsewhere. An Elastic IP address settles it:

```bash
aws ec2 allocate-address --region REGION --domain vpc
aws ec2 associate-address --region REGION --instance-id INSTANCE_ID --allocation-id eipalloc-YOUR_ALLOCATION
```

The first command prints the `eipalloc-…` identifier to carry into the second. Then create your domain's `A` record to that address. AWS bills public IPv4 addresses, elastic or not: check your account's pricing before leaving it running.

Without an Elastic IP, dynamic DNS remains: a service that updates the record every time the instance starts. Installing and watching it is up to you; this guide does not provide it.

## 4. Prepare the instance

Amazon Linux 2023 ships Docker through `dnf`, but not the `docker compose` plugin. The `scripts/preparer-ec2.sh` script installs both, adds your account to the `docker` group and creates a 1 GB swap file if there is none. Connected to the instance:

```bash
curl -fsSLO https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/preparer-ec2.sh
less preparer-ec2.sh
sudo sh preparer-ec2.sh
```

Read it before running it, it is short. The Compose plugin is a pinned version, downloaded from Docker and rejected if its SHA-256 checksum is not the one written in the script. The script touches neither the security group, nor the IP address, nor your AWS account. Run again, it only redoes what is missing. `ZELIJ_SWAP_MO=0` skips the swap file, `ZELIJ_SWAP_MO=2048` asks for 2 GB.

Log out and back in: your account then reaches Docker without `sudo`.

## 5. Install the office, then put it on https

```bash
curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh
```

The office starts in `./zelij-core`, reachable from the instance only. To put it online, open `zelij-core/.env`:

```bash
# to fill in
FONDATEUR_EMAIL=you@your-domain.com
CORE_DOMAINE=office.your-domain.com
APP_ORIGIN=https://office.your-domain.com
# to delete: the CORE_ENV=local line written by the installation script
# to replace: the COMPOSE_FILE line, to add Caddy
COMPOSE_FILE=docker-compose.yml:docker-compose.image.yml:docker-compose.tls.yml
```

Also fill in the model key and SMTP (chapter 6), then:

```bash
cd zelij-core && docker compose up -d
```

The `CORE_ENV=local` line is for a trial on a machine only you can reach: the sign-in link is then written to the logs (`docker compose logs core-app | grep /connexion/`), no e-mail is sent and the daily backup does not run. An office open to the Internet does not stay in that mode.

Check: `https://office.your-domain.com/healthz` answers, and `http://` redirects to `https://`. If the certificate does not arrive, it is almost always port 80 closed or the domain not yet pointing to the instance. What `docker-compose.tls.yml` does is detailed in docs/INSTALLATION.en.md, chapter 5.

## 6. Sign-in links through Amazon SES

In production, the office sends sign-in links by SMTP only, and the daily backup does not run as long as the office stays in `CORE_ENV=local`. On AWS, Amazon SES provides the SMTP:

1. In the SES console of your region, verify the sending identity: your domain, or failing that an address.
2. Create SMTP credentials ("SMTP settings", "Create SMTP credentials"). These are not your AWS access keys: SES makes a username and a password reserved for sending.
3. A new SES account is in the "sandbox": it only writes to verified addresses. For an office with a single founder, verifying your own address is enough; to write to others, request to leave the sandbox.

```bash
# in .env
SMTP_HOST=email-smtp.REGION.amazonaws.com
SMTP_PORT=587
SMTP_USERNAME=ses-smtp-username
SMTP_PASSWORD=ses-smtp-password
SMTP_FROM_EMAIL=office@your-domain.com
```

`SMTP_FROM_EMAIL` must belong to the verified identity. Any other SMTP service works as well: nothing in the office is specific to SES.

## 7. Stop the instance when it is idle (optional)

To spare a credit or a free tier, a CloudWatch alarm can stop the instance after an hour without activity:

```bash
aws cloudwatch put-metric-alarm --region REGION --alarm-name zelij-core-idle-stop \
  --namespace AWS/EC2 --metric-name CPUUtilization --dimensions Name=InstanceId,Value=INSTANCE_ID \
  --statistic Average --period 300 --evaluation-periods 12 --threshold 2 --comparison-operator LessThanThreshold \
  --alarm-actions arn:aws:automate:REGION:ec2:stop
```

Weigh what it costs: until someone starts the instance again, the office is offline, so is the site the Builder deploys on the same machine, scheduled tasks do not run and the night's backup does not happen. With an Elastic IP, the instance gets its address back on restart; without one, see chapter 3.

In the console, the stop decided by the alarm shows as a user-initiated stop. An alarm only acts on a state change: after the first restart, let a cycle go by and check that it stops the instance again.

## 8. What this guide does not cover

- Publishing the site to S3 and CloudFront: the Builder's deployment targets are `ssh` and `ovh` today.
- Amazon Bedrock as a model provider.
- A managed database (RDS): the office uses the PostgreSQL of its own Compose file.

## Troubleshooting

| What you see | What to look at |
|---|---|
| `docker: 'compose' is not a docker command` | Chapter 4 was not done, or not to the end |
| `permission denied` on the Docker socket | You did not log back in after the script |
| The office restarts in a loop on a 1 GB instance | `swapon --show`: if it prints nothing, run the script again |
| The certificate does not arrive | Port 80 closed in the security group, or the domain pointing elsewhere |
| The office no longer answers after a stop then a start | The address changed: chapter 3 |
| SSH stops getting through while the office answers over https | Your workstation's address changed: update the port 22 rule (chapter 2) |
| No sign-in link received | SES in sandbox and address not verified, or `SMTP_FROM_EMAIL` outside the verified identity |
