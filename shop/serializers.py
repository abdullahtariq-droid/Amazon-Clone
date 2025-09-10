from rest_framework import serializers
from .models import Product, Category, Order, OrderItem, Cart, CartItem


class BaseSerializer(serializers.ModelSerializer):
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    class Meta:
        abstract = True


class CategorySerializer(BaseSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug', 'parent',]


class ProductSerializer(BaseSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),  # must be a queryset
        allow_null=True,  # optional field
        required=False)

    class Meta:
        model = Product
        fields = ['id', 'name', 'slug', 'category', 'description',
                  'price', 'inventory', 'image', 'is_active']

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        if instance.category:
            rep['category'] = {
                "id": instance.category.id,
                "name": instance.category.name,
                "slug": instance.category.slug
            }
        return rep


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(many=True, read_only=True)

    class Meta:
        model = CartItem
        fields = ['id', 'product', 'quantity']


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)

    class Meta:
        model = Cart
        fields = ['id', 'user', 'session_key']


class OrderSerializer(BaseSerializer):
    class Meta:
        model = Order
        fields = [
            'id', 'user', 'address', 'status',
            'total', 'created_at', 'updated_at'
        ]


class OrderItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)

    class Meta:
        model = OrderItem
        fields = ['id', 'order', 'product', 'quantity', 'price']
