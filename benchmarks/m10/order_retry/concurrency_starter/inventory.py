class Inventory:
    def __init__(self, stock):
        self.stock = stock
        self.receipts = {}

    def reserve(self, quantity):
        if type(quantity) is not int or quantity <= 0 or quantity > self.stock:
            raise ValueError('Invalid reservation')
        self.stock -= quantity
        return self.stock
