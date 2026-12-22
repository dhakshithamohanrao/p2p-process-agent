# Run the app

## On your computer

```
uv run python -m pipeline.build
uv run python -m early_warning.run
uv run python serve.py
```

Open http://127.0.0.1:8501. Without a language model, the prepared examples work. To ask your own
questions, copy `.env.example` to `.env` and fill it in.

## In a container

```
docker build -t p2p .
docker run --rm -p 8501:8501 --env-file .env p2p
```

The first build downloads the log and builds the database. That can take a while. The finished image
holds only the small database, not the log. Do not build an image with your `.env` inside; the
`.dockerignore` file prevents it.

## On Azure

You need an Azure account, [Terraform](https://developer.hashicorp.com/terraform/install) and the
Azure CLI. Push the image to a registry the app can read, then:

```
az login
cd infra
terraform init
terraform apply
```

Terraform shows every resource and its settings before it creates anything. Put the values in a
`terraform.tfvars` file, which git ignores.

| Protection | What it does | What it does not do |
|---|---|---|
| `P2P_PUBLIC=1` | Nobody can approve a proposal on the public page. | |
| `P2P_DAILY_LIMIT` | Stops after a number of questions a day. | The count starts again when the container restarts. Set a spending limit at the model provider too. |
| Budget | Azure sends an email at half the budget. | It does not switch anything off. |
| Service on 127.0.0.1 | Only the pages are reachable from outside. | |

`terraform destroy` removes everything again.

**Status:** GitHub builds the container, starts it with a tiny log and checks the Terraform files on
every change. The app has not been deployed to Azure yet, because that needs an account.
