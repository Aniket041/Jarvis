set -eu
cd /tmp/work
files="src/frontend/handlers.go src/frontend/rpc.go src/frontend/templates/home.html src/productcatalogservice/product_catalog.go"
sha256sum $files > /tmp/original
echo "fixture unrelated edit" >> src/frontend/README.md
sha256sum src/frontend/README.md > /tmp/unrelated
git apply --check feature.patch
git apply feature.patch
for service in frontend productcatalogservice; do
  echo "Building and testing $service"
  (cd src/$service && go mod download && GOPROXY=off go test -mod=readonly ./... && GOPROXY=off go build -mod=readonly -o /tmp/$service .)
done
(cd src/frontend && GOPROXY=off go build -o /tmp/deps /tmp/work/dependencies.go)
/tmp/deps >/tmp/deps.log 2>&1 &
(cd src/productcatalogservice && PORT=3550 DISABLE_PROFILER=1 exec /tmp/productcatalogservice) >/tmp/catalog.log 2>&1 &
export PRODUCT_CATALOG_SERVICE_ADDR=127.0.0.1:3550
for svc in CURRENCY CART RECOMMENDATION CHECKOUT SHIPPING AD SHOPPING_ASSISTANT; do export "${svc}_SERVICE_ADDR=127.0.0.1:7091"; done
(cd src/frontend && BASE_URL=/shop ENV_PLATFORM=local exec /tmp/frontend) >/tmp/frontend.log 2>&1 &
for i in $(seq 1 40); do
  if curl -fsS --max-time 2 http://127.0.0.1:8080/shop/ >/dev/null 2>&1; then break; fi
  sleep .5
done
if ! python3 -c "import json,check_storefront_search as c; c.cases=lambda:json.load(open('cases.json')); c.main()" --base-url http://127.0.0.1:8080/shop/; then
  tail -n 20 /tmp/frontend.log /tmp/catalog.log /tmp/deps.log
  exit 1
fi
git apply -R feature.patch
sha256sum -c /tmp/original /tmp/unrelated


