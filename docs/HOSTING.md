# Putting NEXUS on the internet, free

With **Railway**. Its free plan needs no credit card and has no end date. Read and tested on 26 December 2026; offers like this change, so check [their page](https://docs.railway.com/pricing/free-trial) first.

> **Made-up data only.** This is for showing the project. For real cases, everything in [Safeguards](SAFEGUARDS.md#before-real-cases) has to be settled first.

## What you get, and its limits

| | |
|---|---|
| Memory | 512 MB. NEXUS needed 240 MB at the most in a test with scans and 20,000 calls |
| Storage | 500 MB, kept when NEXUS restarts |
| Use per month | Worth $5. When it is used up, NEXUS stops until the next month; the data is kept |
| Address | `something.up.railway.app`, with HTTPS |
| Country | Railway chooses it |

## Setting it up

The names of the buttons may differ a little.

1. **Account.** Sign up at [railway.com](https://railway.com), best with your GitHub account.
2. **Project.** Choose *New Project*, then *Deploy from GitHub repo*, and pick NEXUS. Railway finds the `Dockerfile` by itself. The first start fails on purpose, because the next step is missing: *NEXUS has no volume here*.
3. **Volume.** Add a volume to the service, with the mount path `/data`. Everything NEXUS stores is there. Without it, all cases would be lost at every restart, so NEXUS refuses to start.
4. **Variables.** Add these two to the service:

   | Name | Value |
   |---|---|
   | `FIRST_ADMIN_EMAIL` | Your e-mail address for signing in |
   | `FIRST_ADMIN_PASSWORD` | A password for the first sign-in only, at least 10 characters. Not one you use elsewhere |

5. **Health check.** In the settings of the service, set the health check path to `/api/v1/readyz`.
6. **Sleeping.** Switch *Serverless* on, so that NEXUS rests when nobody uses it and saves your monthly $5.
7. **Address.** Under *Settings*, *Networking*, choose *Generate Domain*.
8. **Deploy** again, and open the address.
9. **Sign in** with the e-mail address and password from step 4. NEXUS asks for a new password at once. Then **delete the variable `FIRST_ADMIN_PASSWORD`**; it is not needed any more.

## Afterwards

- **Other people.** They choose *Request access* on the sign-in page and you approve them on the *Users* page, or you create their accounts there. Nobody gets in without you. `ALLOW_SIGNUP=false` switches requests off.
- **The demonstration cases** are there for everybody who is signed in. `DEMO_CASES=false` keeps them out of a new installation; it does not remove cases that are already there.
- **After a rest** the first visit takes some seconds and may show an error once. Load the page again.
- **Logs.** If something does not start, the reason is in the logs of the service.

## Trying it on your own computer first

With [Docker](https://www.docker.com/):

```
docker build -t nexus .
docker run -p 127.0.0.1:8080:8001 -v nexus-data:/data -e FIRST_ADMIN_EMAIL=you@example.com -e FIRST_ADMIN_PASSWORD=<password> nexus
```

The container is not tied to Railway. It runs wherever containers run, as long as `/data` is kept and a web server in front of it takes care of HTTPS. Browsers send the sign-in only over HTTPS; most make an exception for `localhost`.
