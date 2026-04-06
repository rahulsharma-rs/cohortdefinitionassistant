# Deploying the Pre-Baked Container to GCP via `gcloud`

Because your `.gitignore` correctly blocks your 1.2 GB database from going to GitHub, utilizing the automatic Cloud Build from GitHub will completely ignore those files and cause the container to fail on startup.

The absolute best way to deploy this app while securely sealing your database inside the container is to build the image **locally** on your Mac, and push the fully finished image directly to Google Cloud Run!

Here are the step-by-step `gcloud` commands to do this using your Project ID (`tribal-spanner-390619`).

---

### Step 1: Prepare Google Cloud
Run these commands in your terminal to enable the required tools and authenticate your local Docker daemon with Google Cloud:

```bash
# Set your active project
gcloud config set project tribal-spanner-390619

# Enable Artifact Registry and Cloud Run
gcloud services enable artifactregistry.googleapis.com run.googleapis.com

# Tell local Docker how to authenticate with GCP's us-central1 region
gcloud auth configure-docker us-central1-docker.pkg.dev
```

---

### Step 2: Create a Docker Repository
Google Cloud requires a repository to hold your Docker images. We'll create one named `cora-repo` in `us-central1`:

```bash
gcloud artifacts repositories create cora-repo \
  --repository-format=docker \
  --location=us-central1 \
  --description="Docker repository for Cora"
```
*(If you've already created this in the past, it might throw an "already exists" warning. Just ignore it and move on).*

---

### Step 3: Build & Tag the Image Locally
Now we tell Docker to build the image using your local files (including the massive `database/` folder) and tag it with the Google Cloud registry URL so it knows where to push it. 

Make sure you run this from the root of your project:

```bash
docker build --platform linux/amd64 -t us-central1-docker.pkg.dev/tribal-spanner-390619/cora-repo/cora-datalens:latest .
```
*(Since all the FAISS Data is safely on your Mac, Docker will bake it perfectly into the image without hitting any permission errors).*

---

### Step 3.5: (Optional) Test the Image Locally in Docker Desktop
Because your `.env` file is safely blocked from the container build, the image itself won't have your API keys. Before pushing it to Google Cloud, you can test the built image in Docker Desktop by passing your local `.env` file at runtime!

```bash
docker run -p 8080:8080 --env-file Backend/.env us-central1-docker.pkg.dev/tribal-spanner-390619/cora-repo/cora-datalens:latest
```
*(Once it's running, open `http://localhost:8080` in your browser. The `--env-file Backend/.env` flag securely feeds your `OPENAI_API_KEY` and `GOOGLE_API_KEY` into the container only while it runs).*

---
### Step 4: Push the Image to GCP
Upload your massive assembled image layer directly to your new GCP Artifact Registry:

```bash
docker push us-central1-docker.pkg.dev/tribal-spanner-390619/cora-repo/cora-datalens:latest
```
*(This may take a few minutes depending on your internet upload speed as it is uploading the ~1.5 GB image).*

---

### Step 5: Deploy via the Google Cloud Run UI
Now that your massive assembled image is safely stored in Google's Artifact Registry, we will use the GCP Console web interface to deploy it.

1.  Open your web browser and go to the [Google Cloud Run Console](https://console.cloud.google.com/run).
2.  Click the **Deploy Container** drop-down at the top, and select **Service**.
3.  Select **Deploy one revision from an existing container image**.
4.  In the "Container image URL" box, click **SELECT**.
    - A panel will slide out. Navigate to **Artifact Registry** -> **cora-repo** -> **cora-datalens**.
    - Click the image tag (e.g., `latest`) and click **SELECT**.
5.  **Service name**: Enter `cora-datalens`.
6.  **Region**: Select `us-central1` (or your preferred region).
7.  Under **Authentication**, select **Allow unauthenticated invocations** (so you can access the website publicly).
8.  Expand the **Container(s), Volumes, Networking, Security** section at the bottom:
    - **Container tab**:
        - Change **Memory** to at least **2 GiB** (or 4 GiB for better performance).
    - **Variables & Secrets tab**:
        - Click **ADD VARIABLE** to add your API keys (e.g., Name: `OPENAI_API_KEY` or `GOOGLE_API_KEY`, Value: your key).
        - **IMPORTANT**: Do *not* add any volume mounts, and do *not* add `VECTOR_DB_PATH`, `CATALOG_DIR`, or `SQLITE_DB_PATH`. Since everything is baked into the container, telling Cloud Run to look elsewhere would break the app.
        - *(Alternatively, if you setup Secret Manager, use "Reference a secret" instead of raw variables).*
9.  Click **CREATE** at the bottom of the page.

---

## Final Verification
Once you click Create, Cloud Run will take a few moments to spin up the container and route traffic to it.

1. Watch the progress in the GCP UI.
2. Once you see a green checkmark, Cloud Run will provide a public URL near the top of the page (e.g., `https://cora-datalens-xxxx.a.run.app`).
3. Open the URL in your browser! Your app will start rapidly because the database index is completely local to the container.
