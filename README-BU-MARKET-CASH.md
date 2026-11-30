# Liaison BU-Market Cash

BU-Market Cash est la source de vérité des soldes et mouvements de portefeuille. Les commandes sont calculées dans BU-Market, puis les montants vérifiés par le backend sont envoyés au service Cash. Le navigateur ne peut pas choisir le montant à débiter ni le bénéficiaire.

Depuis le dossier `BU-Market-backend/virtual_market`, dans le terminal qui lance Django, configurez l’URL du backend Cash et le même secret de service que dans `BU-Market-Cash-backend` :

```powershell
$env:BU_MARKET_CASH_API_URL = "http://127.0.0.1:8001/api"
$env:BU_MARKET_CASH_SERVICE_TOKEN = "meme-secret-long-aleatoire-que-dans-le-backend-Cash"
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

Dans le terminal du backend Cash, définissez `MARKETPLACE_SERVICE_TOKEN` avec exactement la même valeur avant de lancer Cash. Appliquez également ses migrations avec `python manage.py migrate`, puis démarrez-le sur le port `8001`.

Le frontend affiche le portefeuille sur `/portefeuille`. Son URL Cash est configurée avec `VITE_BU_MARKET_CASH_API_URL` dans le fichier `.env` du frontend. Pour un appareil différent du PC serveur, remplacez `127.0.0.1` par l’adresse IP du PC.

La confirmation du panier est payée immédiatement : le solde du client est débité, puis le total de chaque commerçant est crédité. Si le solde est insuffisant ou Cash indisponible, la commande et la décrémentation du stock sont annulées. L’annulation d’une commande encore en attente déclenche un remboursement; elle est refusée si le commerçant a déjà dépensé les fonds reçus.
