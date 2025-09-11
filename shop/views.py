from urllib import request
from rest_framework import status
from rest_framework.decorators import action
from rest_framework import viewsets, renderers, permissions
from rest_framework.response import Response
from rest_framework.reverse import reverse
from django.shortcuts import redirect
from .models import Product, Category, Cart, CartItem, Order, OrderItem
from .serializers import (
    ProductSerializer, CategorySerializer,
    CartSerializer, CartItemSerializer,
    OrderSerializer, OrderItemSerializer
)


class BaseJinjaViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.AllowAny]
    renderer_classes = [renderers.JSONRenderer, renderers.TemplateHTMLRenderer]

    search_fields = []  # override in subclasses if needed

    def filter_queryset(self, queryset):
        """Add search filter automatically if ?search= is in query params"""
        query = self.request.GET.get(
            "search") or self.request.query_params.get("search")
        if query and self.search_fields:
            from django.db.models import Q
            q_objects = Q()
            for field in self.search_fields:
                kwargs = {f"{field}__icontains": query}
                q_objects |= Q(**kwargs)
            queryset = queryset.filter(q_objects)
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        if request.accepted_renderer.format == "html":
            # generic template fallback if subclass doesn’t override
            return Response(
                {"objects": queryset, "search": request.GET.get("search", "")},
                template_name="list.html"
            )
        return super().list(request, *args, **kwargs)


# ---------- PRODUCT ----------
class ProductViewSet(BaseJinjaViewSet):
    queryset = Product.objects.filter(is_active=True)
    serializer_class = ProductSerializer

    search_fields = ["name", "description"]

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        search_term = request.GET.get("search", "")

        if request.accepted_renderer.format == 'html':
            return Response(
                {'products': qs, "search": search_term},
                template_name="product_list.html"
            )
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(
            data={**request.data, **request.FILES})
        print(">>> CREATE endpoint hit with data:", request.data)
        if serializer.is_valid():
            serializer.save()
            if request.accepted_renderer.format == 'html':
                products = Product.objects.filter(is_active=True)
                return Response(
                    {"products": Product.objects.filter(is_active=True)},
                    template_name="product_list.html",
                    status=status.HTTP_201_CREATED
                )

            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            if request.accepted_renderer.format == 'html':
                categories = Category.objects.all()
                return Response(
                    {"serializer": serializer,
                     "categories": categories,
                     "errors": serializer.errors,
                     "form_action": "/api/products/"},
                    template_name="product_form.html",
                    status=status.HTTP_400_BAD_REQUEST
                )
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            print("POST DATA:", request.data)

    @action(detail=False, methods=["get"])
    def new(self, request):
        """Custom endpoint to render empty form"""
        serializer = ProductSerializer(data={})
        categories = Category.objects.all()

        # or POST, depending on your form
        selected_category = request.GET.get("category")
        if selected_category:
            try:
                # convert to int for comparison
                selected_category = int(selected_category)
            except ValueError:
                selected_category = None
        return Response({
            "serializer": serializer,
            "categories": categories,
            "selected_category": None, },
            template_name="product_form.html")

    def retrieve(self, request, *args, **kwargs):
        product = self.get_object()
        if request.accepted_renderer.format == 'html':
            return Response({'product': product}, template_name='product_detail.html')
        return super().retrieve(request, *args, **kwargs)

# ---------- CATEGORY ----------


class CategoryViewSet(BaseJinjaViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    search_fields = ["name", "description"]

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        if request.accepted_renderer.format == 'html':
            return Response({
                'categories': qs, "search": search_term},
                template_name='category_list.html')
        return super().list(request, *args, **kwargs)


# ---------- CART ----------
class CartViewSet(BaseJinjaViewSet):
    queryset = Cart.objects.all()
    serializer_class = CartSerializer

    search_fields = ["name", "description"]

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        if request.accepted_renderer.format == 'html':
            return Response({
                'carts': qs, "search": search_term},
                template_name='cart_list.html')
        return super().list(request, *args, **kwargs)

    @action(detail=False, methods=["post"])
    def add(self, request):
        product_id = request.data.get("product")
        quantity = int(request.data.get("quantity", 1))

        if not product_id:
            return Response({"error": "Product ID is required"}, status=400)

        # for now, use a fixed cart (id=1) until you tie carts to users
        cart, created = Cart.objects.get_or_create(
            user=request.user if request.user.is_authenticated else None,
            defaults={
                "session_key": request.session.session_key or request.session.create()}
        )

        try:
            product = Product.objects.get(id=product_id)
        except Product.DoesNotExist:
            return Response({"error": "Product not found"}, status=400)

        item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            defaults={"quantity": quantity}
        )
        if not created:
            item.quantity += quantity
            item.save()

        if request.accepted_renderer.format == 'html':
            return redirect(f"/api/carts/{cart.id}/")

        return Response(CartItemSerializer(item).data, status=201)

    def retrieve(self, request, *args, **kwargs):
        cart = self.get_object()
        items = cart.items.all()

        cart_items = []
        total = 0
        for item in items:
            line_total = float(item.product.price) * item.quantity
            total += line_total
            cart_items.append({
                "product": item.product,
                "quantity": item.quantity,
                "price": float(item.product.price),
                "line_total": line_total,
            })
        if request.accepted_renderer.format == 'html':
            return Response(
                {"cart": cart, "cart_items": cart_items, "total": total},
                template_name="cart_detail.html"
            )
        return super().retrieve(request, *args, **kwargs)

    @action(detail=True, methods=["get", "post"])
    def checkout(self, request, pk=None):
        cart = self.get_object()
        items = cart.items.all()

        if not items.exists():
            return Response({"error": "Cart is empty"}, status=status.HTTP_400_BAD_REQUEST)

        # create an order
        order = Order.objects.create(
            user=cart.user if cart.user else None,
            # safe fallback  # you can add address handling later
            address=getattr(cart.user, "default_address", None)
        )

        # move items into OrderItems
        order_total = 0
        for item in items:
            line_total = item.product.price * item.quantity
            order_total += line_total
            OrderItem.objects.create(
                order=order,
                product=item.product,
                quantity=item.quantity,
                price=item.product.price
            )

        # update total
        order.total = order_total
        order.save()

        from .utils import send_order_status_email
        send_order_status_email(order)

        # clear cart after checkout
        items.delete()

        # HTML request → redirect
        if request.accepted_renderer.format == "html":
            return redirect(f"/api/orders/{order.id}/")

        # otherwise return JSON for API clients
        return Response(
            {
                "message": "Checkout successful!",
                "order_id": order.id,
                "order_url": reverse("order-detail", args=[order.id], request=request),
            },
            status=status.HTTP_201_CREATED
        )


# ---------- CART ITEM ----------
class CartItemViewSet(BaseJinjaViewSet):
    queryset = CartItem.objects.all()
    serializer_class = CartItemSerializer
    search_fields = ["name", "description"]

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        if request.accepted_renderer.format == 'html':
            return Response({
                'cart_items': qs,  "search": search_term},
                template_name='cartitem_list.html')
        return super().list(request, *args, **kwargs)


# ---------- ORDER ----------
class OrderViewSet(BaseJinjaViewSet):
    queryset = Order.objects.all()
    serializer_class = OrderSerializer

    search_fields = ["name", "description"]

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        if request.accepted_renderer.format == 'html':
            return Response({
                'orders': qs,  "search": search_term},
                template_name='order_list.html')
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        order = self.get_object()
        if request.accepted_renderer.format == 'html':
            return Response(
                {"order": order, "items": order.items.all()},
                template_name="order_detail.html"
            )
        return super().retrieve(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)

        if response.status_code in [200, 202]:
            order = self.get_object()
            from .utils import send_order_status_email
            email_sent = send_order_status_email(order)
            if email_sent:
                print(f" Email sent to {order.user.email}")
            else:
                print(" Email not sent")

        return response


# ---------- ORDER ITEM ----------
class OrderItemViewSet(BaseJinjaViewSet):
    queryset = OrderItem.objects.all()
    serializer_class = OrderItemSerializer

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        if request.accepted_renderer.format == 'html':
            return Response({'order_items': qs}, template_name='orderitem_list.html')
        return super().list(request, *args, **kwargs)
