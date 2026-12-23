def submit(inventory, key, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError('Invalid quantity')
    with inventory.order_lock:
        if key in inventory.receipts:
            previous_quantity, balance = inventory.receipts[key]
            if quantity != previous_quantity:
                raise ValueError('Conflicting quantity')
            return balance
        balance = inventory.reserve(quantity)
        inventory.receipts[key] = quantity, balance
        return balance
