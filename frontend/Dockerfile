FROM node:20-alpine

WORKDIR /app

# 复制 package.json
COPY package.json .

# 安装依赖
RUN npm install

# 复制源码
COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host"]
