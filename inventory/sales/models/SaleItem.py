from django.db import models


class SaleItem(models.Model):
    sale = models.ForeignKey(
        "sales.Sale", on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "products.BranchProduct", on_delete=models.CASCADE, related_name="sales"
    )
    stock_batch = models.ForeignKey(
        "stock.StockBatch", on_delete=models.CASCADE, related_name="sales", null=True
    )
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=0, null=True, blank=True
    )
    discount = models.DecimalField(
        max_digits=10, decimal_places=0, null=True, blank=True
    )

    unit_cost = models.DecimalField(max_digits=16, decimal_places=4, null=True)

    def line_total(self):
        return int(
            self.quantity
            * (
                self.unit_price
                if self.unit_price is not None
                else self.stock_batch.selling_price
            )
        )

    def get_cost(self):
        return int(
            self.quantity
            * (
                self.unit_cost
                if self.unit_cost is not None
                else self.stock_batch.get_item_cost()
            )
        )

    def expected_income(self):
        return int(
            self.quantity
            * (
                self.unit_price
                if self.unit_price is not None
                else self.stock_batch.selling_price
            )
        )

    def expected_profit(self):
        return self.expected_income() - self.get_cost()
