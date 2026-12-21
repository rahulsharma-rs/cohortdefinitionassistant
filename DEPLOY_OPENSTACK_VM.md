# Deploying to an OpenStack Ubuntu VM (with Docker & Nginx)

For updates to the running CORA service, follow the [release plan](DEPLOY_CORA_RELEASE.md).
The steps below are for a fresh installation.

This guide provides step-by-step instructions for deploying your massive pre-baked Docker container to an OpenStack VM running Ubuntu 24.04 LTS.

We assume your VM already has **Docker** and **Nginx** installed.

---

## Step 1: Transfer your `.env` File to the VM
Since your API keys are intentionally excluded from the Docker image (for security), you must place your `.env` file directly on the Ubuntu server.

1. SSH into your OpenStack VM.
2. Create a directory for the app and your environment file:
   ```bash
   mkdir -p ~/cora-deployment
   cd ~/cora-deployment
   nano .env
   ```
3. Paste in your API keys:
   ```env
   OPENAI_API_KEY=sk-proj-...
   GOOGLE_API_KEY=AIzaSy...
   ```
   *(Make sure you **do not** include `VECTOR_DB_PATH` or `SQLITE_DB_PATH` so the container uses its baked-in database!)*
4. Save and exit (`Ctrl+O`, `Enter`, `Ctrl+X`).

---

## Step 2: Transfer Your Code to the VM
To build the image on the VM, you need all of your project files (including the massive `database` folder) on the server.

### Option A: Via Git (If database is not tracked)
If your code is on GitHub, you can clone it, but you will still need to manually transfer the `database` folder if it's in your `.gitignore`.
1. On the VM: `git clone https://github.com/your-username/cohortdefinitionassistant.git ~/cora-deployment`
2. On your Mac (to transfer the database):
   ```bash
   scp -r database/ ubuntu@YOUR_VM_IP:~/cora-deployment/database/
   ```

### Option B: Transfer a committed source archive

On your Mac, archive the committed source. Substitute the target VM and release
directory for the fresh installation.

```bash
git archive --format=tar HEAD | ssh ubuntu@YOUR_VM_IP 'mkdir -p ~/cora-deployment && tar -xf - -C ~/cora-deployment'
```

Provision the catalog files and database separately before running the image build.

---

## Step 3: Build the Docker Image Natively
Now that your code and database are on the VM, you can build the container locally on the server.
*(Note: Because your Ubuntu VM is already a Linux/amd64 environment, Docker doesn't need to emulate anything like it did on your Mac, so the build will be perfectly native!)*

1. Navigate into the project directory on the VM:
   ```bash
   cd ~/cora-deployment
   ```
2. Build the Docker image:
   ```bash
   docker build -t cora-datalens:latest .
   ```

---

## Step 4: Run the Docker Container
Once the image finishes building, run the container in the background. Bind it to `127.0.0.1:8081` behind Nginx.

```bash
docker run -d \
  --name cora-app \
  --restart unless-stopped \
  --env-file .env \
  -p 127.0.0.1:8081:8080 \
  cora-datalens:latest
```
*(Note: Binding to port `8081` on the host ensures it doesn't conflict with other services on the VM.)*

---

## Step 4: Configure Nginx as a Reverse Proxy
Nginx will listen on port 80 and route traffic to the Docker container through `127.0.0.1:8081`.

1. Create a new Nginx configuration file:
   ```bash
   sudo nano /etc/nginx/sites-available/cora
   ```

2. Paste the following configuration (replace `YOUR_DOMAIN_OR_IP` with your VM's public IP address or domain name):
   ```nginx
   server {
       listen 80;
       server_name YOUR_DOMAIN_OR_IP;

       location / {
           proxy_pass http://127.0.0.1:8081;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;

           # Support for Server-Sent Events (SSE) streaming
           proxy_buffering off;
           proxy_cache off;
           proxy_read_timeout 3600;
       }
   }
   ```
   *(Note: The SSE streaming headers are crucial for your app's real-time progress updates to work!)*

3. Enable the site by creating a symlink:
   ```bash
   sudo ln -s /etc/nginx/sites-available/cora /etc/nginx/sites-enabled/
   ```

4. Remove the default Nginx configuration (optional, but prevents conflicts):
   ```bash
   sudo rm /etc/nginx/sites-enabled/default
   ```

5. Test the Nginx configuration for syntax errors:
   ```bash
   sudo nginx -t
   ```

6. Restart Nginx to apply the changes:
   ```bash
   sudo systemctl restart nginx
   ```

---

## Final Verification
1. Ensure your OpenStack Security Groups (firewall) allow inbound TCP traffic on Port 80.
2. Open your browser and navigate to `http://YOUR_VM_IP`.
3. The app should load instantly because the massive database is completely self-contained within the Docker image!
