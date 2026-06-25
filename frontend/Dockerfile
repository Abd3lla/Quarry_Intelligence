FROM node:20-slim

WORKDIR /app

# Install dependencies first for layer caching
COPY package.json package-lock.json ./
RUN npm install

# Copy the rest of the code
COPY . .

EXPOSE 3000

# Start the Next.js app
CMD ["npm", "run", "dev"]