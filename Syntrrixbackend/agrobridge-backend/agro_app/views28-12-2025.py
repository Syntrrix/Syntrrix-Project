from django.db.models import Q, F
from django.db.models import Sum
from django.db.models import Sum, F, ExpressionWrapper, DecimalField
import logging

from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User, UserRole, Supplier, Product, ProductPurchase, SupplierPayment, InventoryTransaction
from .permissions import IsAdmin, IsSeller
from .serializers import (
    BuyerRegistrationSerializer,
    LoginSerializer,
    SellerRegistrationSerializer,
    UserDetailSerializer,
    SupplierSerializer,
    ProductSerializer,
    # BatchSerializer,
    ProductPurchaseSerializer,
    SupplierPaymentSerializer,
    InventoryTransactionSerializer,
)

logger = logging.getLogger(__name__)


class LoginAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            user = serializer.validated_data["user"]
            refresh = RefreshToken.for_user(user)

            user_data = {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "phone": user.phone,
                "role": {
                    "id": user.role.role_id,
                    "name": user.role.name,
                },
                "status": user.status,
            }

            if hasattr(user, "meta"):
                user_data["meta"] = {
                    "pan_number": user.meta.pan_number,
                    "account_holder_name": user.meta.account_holder_name,
                    "account_number": user.meta.account_number,
                    "ifsc_code": user.meta.ifsc_code,
                    "bank_name": user.meta.bank_name,
                }

            response_payload = {
                "success": True,
                "message": "Login successful.",
                "token_type": "Bearer",
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": user_data,
            }

            return Response(response_payload, status=status.HTTP_200_OK)

        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:  # pragma: no cover - safeguard
            logger.exception("Unexpected error during login")
            return Response(
                {
                    "success": False,
                    "message": "Unexpected error occurred. Please try again later.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class BuyerAPIView(APIView):
    """
    POST: register buyer (public)
    GET: list buyers (admin only)
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAdmin()]
        return [AllowAny()]

    def post(self, request):
        serializer = BuyerRegistrationSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Buyer registered successfully.",
                    "user_id": user.id,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Buyer registration failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to register buyer at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        buyers = (
            User.objects.select_related("role")
            .filter(role__role_id=UserRole.ROLE_BUYER)
            .order_by("-created_at")
        )
        data = UserDetailSerializer(buyers, many=True).data
        return Response(
            {"success": True, "count": len(data), "data": data},
            status=status.HTTP_200_OK,
        )


class SellerAPIView(APIView):
    """
    POST: register seller (public)
    GET: list sellers (admin only)
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAdmin()]
        return [AllowAny()]

    def post(self, request):
        serializer = SellerRegistrationSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Seller registered successfully.",
                    "user_id": user.id,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Seller registration failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to register seller at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        sellers = (
            User.objects.select_related("role", "meta")
            .filter(role__role_id=UserRole.ROLE_SELLER)
            .order_by("-created_at")
        )
        data = UserDetailSerializer(sellers, many=True).data
        return Response(
            {"success": True, "count": len(data), "data": data},
            status=status.HTTP_200_OK,
        )


class SupplierAPIView(APIView):
    """
    POST: add supplier (authenticated seller only)
    GET: list suppliers for authenticated seller, or get specific supplier by supplier_id
    PATCH: update supplier (authenticated seller only)
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """
        Add a new supplier.
        
        The seller_user_id can be obtained from:
        1. The authenticated user's session (request.user.id)
        2. Or explicitly provided in the request data
        
        If seller_user_id is provided in the request, it will be used.
        Otherwise, the authenticated user's ID will be used.
        """
        data = request.data.copy()

        # If seller_user_id is not provided, use the authenticated user's ID
        if "seller_user" not in data and request.user.id:
            data["seller_user"] = request.user.id

        serializer = SupplierSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
            supplier = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Supplier added successfully.",
                    "supplier_id": supplier.supplier_id,
                    "data": SupplierSerializer(supplier).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Supplier creation failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to add supplier at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """
        Get suppliers for the authenticated seller.
        
        Query params:
        - supplier_id (optional): Get a specific supplier by ID
        
        If supplier_id is provided, returns a single supplier.
        Otherwise, returns all suppliers for the authenticated user.
        """
        supplier_id = request.query_params.get("supplier_id")
        
        try:
            if supplier_id:
                # Get specific supplier
                supplier = Supplier.objects.get(
                    supplier_id=supplier_id,
                    seller_user=request.user
                )
                return Response(
                    {
                        "success": True,
                        "data": SupplierSerializer(supplier).data,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                # Get all suppliers for the authenticated seller
                suppliers = Supplier.objects.filter(
                    seller_user=request.user
                ).order_by("-created_at")
                
                data = SupplierSerializer(suppliers, many=True).data
                return Response(
                    {
                        "success": True,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
        except Supplier.DoesNotExist:
            return Response(
                {"success": False, "message": "Supplier not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch suppliers")
            return Response(
                {
                    "success": False,
                    "message": "Unable to fetch suppliers at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        """
        Update an existing supplier (partial update).
        
        Query params:
        - supplier_id (required): The ID of the supplier to update
        
        Body: Fields to update (supplier_name, email_id, mobile_number, etc.)
        """
        supplier_id = request.query_params.get("supplier_id")
        
        if not supplier_id:
            return Response(
                {"success": False, "message": "supplier_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            # Get the supplier and verify ownership
            supplier = Supplier.objects.get(
                supplier_id=supplier_id,
                seller_user=request.user
            )
            
            # Prevent changing seller_user
            data = request.data.copy()
            data.pop("seller_user", None)
            
            serializer = SupplierSerializer(supplier, data=data, partial=True)
            serializer.is_valid(raise_exception=True)
            updated_supplier = serializer.save()
            
            return Response(
                {
                    "success": True,
                    "message": "Supplier updated successfully.",
                    "data": SupplierSerializer(updated_supplier).data,
                },
                status=status.HTTP_200_OK,
            )
        except Supplier.DoesNotExist:
            return Response(
                {"success": False, "message": "Supplier not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Supplier update failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to update supplier at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ProductAPIView(APIView):
    """
    POST: add product (admin only)
    GET: list products (public)
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAdmin()]

    def post(self, request):
        """Add a new product (admin only)."""
        serializer = ProductSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            product = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Product added successfully.",
                    "product_id": product.product_id,
                    "data": ProductSerializer(product).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Product creation failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to add product at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """Get all products."""
        products = Product.objects.all().order_by("-created_at")
        data = ProductSerializer(products, many=True).data
        return Response(
            {"success": True, "count": len(data), "data": data},
            status=status.HTTP_200_OK,
        )





class SupplierPurchaseHistoryAPIView(APIView):
    """
    POST: add purchase record (seller only)
    GET: get purchase history by supplier_id (authenticated users)
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSeller()]
        return [IsAuthenticated()]

    def post(self, request):
        """
        Add a new purchase record (seller only).
        Accepts multiple line items in 'items' field.
        If a product in the line item does not exist, create it with the provided details (product_name, purchase_price, selling_price, gst, etc.).
        Product details are only set on creation, never updated from this API.
        """
        data = request.data.copy()
        items = data.get('items', [])
        # If items is a string (from JSON), parse it
        import json
        if isinstance(items, str):
            try:
                items = json.loads(items)
            except Exception:
                return Response({"success": False, "message": "Invalid items format."}, status=status.HTTP_400_BAD_REQUEST)
        new_items = []
        for item in items:
            product_id = item.get('product') or item.get('product_id')
            product_name = item.get('product_name')
            # Try to get product by id or name
            product = None
            if product_id:
                try:
                    product = Product.objects.get(product_id=product_id)
                except Product.DoesNotExist:
                    product = None
            if not product and product_name:
                # Try to get by name (case-insensitive)
                product = Product.objects.filter(product_name__iexact=product_name).first()
            if not product and product_name:
                # Create new product with required fields
                product_fields = {
                    'product_name': product_name,
                    'purchase_price': item.get('purchase_price'),
                    'sale_price': item.get('selling_price') or item.get('sale_price'),
                    'gst': item.get('gst'),
                    'mrp': item.get('mrp'),
                    'barcode': item.get('barcode'),
                    'unit': item.get('unit'),
                }
                # Remove None values
                product_fields = {k: v for k, v in product_fields.items() if v is not None}
                product = Product.objects.create(**product_fields)
            if product:
                # Always use the product id for the serializer
                item['product'] = product.product_id
                # Pass batch_name as is (no batch id)
            if 'batch' in item:
                item['batch_name'] = item.pop('batch')
            new_items.append(item)
        data['items'] = new_items
        serializer = ProductPurchaseSerializer(data=data, context={'request': request})
        try:
            serializer.is_valid(raise_exception=True)
            purchase = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Purchase record added successfully.",
                    "product_purchase_id": purchase.product_purchase_id,
                    "data": ProductPurchaseSerializer(purchase, context={'request': request}).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Purchase record creation failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to add purchase record at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """
        Get all purchase records for a specific supplier, or all purchases if supplier_id is not provided.
        """
        supplier_id = request.query_params.get("supplier_id")

        try:
            if supplier_id:
                # Verify supplier exists
                supplier = Supplier.objects.get(supplier_id=supplier_id)
                purchases = (
                    ProductPurchase.objects.filter(supplier_id=supplier_id)
                    .order_by("-invoice_date", "-created_at")
                )
                data = ProductPurchaseSerializer(purchases, many=True, context={'request': request}).data
                return Response(
                    {
                        "success": True,
                        "supplier_id": supplier_id,
                        "supplier_name": supplier.supplier_name,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                # Return all purchases for all suppliers
                purchases = ProductPurchase.objects.all().order_by("-invoice_date", "-created_at")
                data = ProductPurchaseSerializer(purchases, many=True, context={'request': request}).data
                return Response(
                    {
                        "success": True,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
        except Supplier.DoesNotExist:
            return Response(
                {"success": False, "message": "Supplier not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch purchase history")
            return Response(
                {
                    "success": False,
                    "message": "Unable to fetch purchase history at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SupplierPaymentAPIView(APIView):
    """
    POST: add payment record (seller only)
    GET: get all invoices/purchases with payment status by supplier_id (authenticated users)
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSeller()]
        return [IsAuthenticated()]

    def post(self, request):
        """Add a new payment record (seller only)."""
        serializer = SupplierPaymentSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            payment = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Payment record added successfully.",
                    "supplier_payment_id": payment.supplier_payment_id,
                    "data": SupplierPaymentSerializer(payment).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Payment record creation failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to add payment record at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """
        Get all purchases with payment status for a specific supplier, or all suppliers if supplier_id is not provided.
        """
        supplier_id = request.query_params.get("supplier_id")

        try:
            if supplier_id:
                # Verify supplier exists
                supplier = Supplier.objects.get(supplier_id=supplier_id)
                # Fetch all purchases for this supplier
                purchases = (
                    ProductPurchase.objects.select_related("supplier", "product")
                    .filter(supplier_id=supplier_id)
                    .order_by("-invoice_date", "-created_at")
                )
                # Build response with payment status
                data = []
                for purchase in purchases:
                    payment_exists = SupplierPayment.objects.filter(
                        product_purchase_id=purchase.product_purchase_id
                    ).exists()
                    # If items exist, get batch_name from first item
                    batch_name = None
                    if hasattr(purchase, 'items') and purchase.items.exists():
                        batch_name = purchase.items.first().batch_name
                    purchase_data = {
                        "product_purchase_id": purchase.product_purchase_id,
                        "supplier_id": purchase.supplier.supplier_id,
                        "supplier_name": purchase.supplier.supplier_name,
                        "invoice_number": purchase.invoice_number,
                        "invoice_date": purchase.invoice_date,
                        "batch_name": batch_name,
                        "payment_status": "received" if payment_exists else "pending",
                    }
                    data.append(purchase_data)
                return Response(
                    {
                        "success": True,
                        "supplier_id": supplier_id,
                        "supplier_name": supplier.supplier_name,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                # Fetch all purchases for all suppliers
                purchases = (
                    ProductPurchase.objects.select_related("supplier", "product")
                    .all()
                    .order_by("-invoice_date", "-created_at")
                )
                data = []
                for purchase in purchases:
                    payment_exists = SupplierPayment.objects.filter(
                        product_purchase_id=purchase.product_purchase_id
                    ).exists()
                    batch_name = None
                    if hasattr(purchase, 'items') and purchase.items.exists():
                        batch_name = purchase.items.first().batch_name
                    purchase_data = {
                        "product_purchase_id": purchase.product_purchase_id,
                        "supplier_id": purchase.supplier.supplier_id,
                        "supplier_name": purchase.supplier.supplier_name,
                        "invoice_number": purchase.invoice_number,
                        "invoice_date": purchase.invoice_date,
                        "batch_name": batch_name,
                        "payment_status": "received" if payment_exists else "pending",
                    }
                    data.append(purchase_data)
                return Response(
                    {
                        "success": True,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
        except Supplier.DoesNotExist:
            return Response(
                {"success": False, "message": "Supplier not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch supplier payment data")
            return Response(
                {
                    "success": False,
                    "message": "Unable to fetch payment data at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

class SupplierOutstandingAPIView(APIView):
    """
    GET: Show outstanding for suppliers (can filter by supplier_id)
    Response: supplier_id, supplier_name, total_amount, paid_amount, outstanding
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        supplier_id = request.query_params.get("supplier_id")

        # Build supplier queryset
        suppliers = Supplier.objects.all()
        if supplier_id:
            suppliers = suppliers.filter(supplier_id=supplier_id)

        result = []
        for supplier in suppliers:
            # Get all purchases for this supplier
            purchases = supplier.purchases.all()
            # Sum total amount from all purchase items
            total_amount = 0
            for purchase in purchases:
                items = purchase.items.all()
                for item in items:
                    total_amount += float(item.purchase_price) * item.quantity

            # Sum paid amount from all payments for this supplier
            paid_amount = SupplierPayment.objects.filter(
                product_purchase__supplier=supplier
            ).aggregate(total_paid=Sum('amount'))['total_paid'] or 0

            outstanding = total_amount - float(paid_amount)

            result.append({
                "supplier_id": supplier.supplier_id,
                "supplier_name": supplier.supplier_name,
                "total_amount": round(total_amount, 2),
                "paid_amount": round(float(paid_amount), 2),
                "outstanding": round(outstanding, 2),
            })

        return Response({
            "success": True,
            "count": len(result),
            "data": result,
        }, status=status.HTTP_200_OK)
    
class ProductDetailAPIView(APIView):
    """
    GET: Fetch product details by product_id (for dropdown autofill)
    """
    def get(self, request):
        product_id = request.query_params.get("product_id")
        if not product_id:
            return Response({"success": False, "message": "product_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            product = Product.objects.get(product_id=product_id)
            data = ProductSerializer(product).data
            # Only return relevant fields for dropdown autofill
            filtered = {
                "product_id": data["product_id"],
                "product_name": data["product_name"],
                "purchase_price": data["purchase_price"],
                "sale_price": data["sale_price"],
                "gst": data["gst"],
                "mrp": data["mrp"],
                "barcode": data["barcode"],
                "unit": data["unit"],
            }
            return Response({"success": True, "data": filtered}, status=status.HTTP_200_OK)
        except Product.DoesNotExist:
            return Response({"success": False, "message": "Product not found."}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            logger.exception("Failed to fetch product details")
            return Response({"success": False, "message": "Unable to fetch product details."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class InventorySummaryAPIView(APIView):
    """
    GET: Get current inventory summary for all products/batches
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Optionally filter by product or batch_name
        product_id = request.query_params.get("product_id")
        batch_name = request.query_params.get("batch_name")

        transactions = InventoryTransaction.objects.all()
        if product_id:
            transactions = transactions.filter(product_id=product_id)
        if batch_name:
            transactions = transactions.filter(batch_name=batch_name)

        # Group by product and batch_name, sum in and out
        summary = (
            transactions.values("product_id", "batch_name")
            .annotate(
                product_name=F("product__product_name"),
                stock_in=Sum("quantity", filter=Q(transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN)),
                stock_out=Sum("quantity", filter=Q(transaction_type=InventoryTransaction.TRANSACTION_TYPE_OUT)),
            )
        )

        result = []
        for entry in summary:
            stock_in = entry["stock_in"] or 0
            stock_out = entry["stock_out"] or 0
            current_stock = stock_in - stock_out
            result.append({
                "product_id": entry["product_id"],
                "product_name": entry["product_name"],
                "batch_name": entry["batch_name"],
                "stock_in": stock_in,
                "stock_out": stock_out,
                "current_stock": current_stock,
            })

        return Response({
            "success": True,
            "count": len(result),
            "data": result,
        }, status=status.HTTP_200_OK)

class InventoryStockInAPIView(APIView):
    """
    POST: Add stock in transaction (add to inventory)
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data.copy()
        data["transaction_type"] = InventoryTransaction.TRANSACTION_TYPE_IN
        serializer = InventoryTransactionSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
            transaction = serializer.save()
            return Response({
                "success": True,
                "message": "Stock in recorded successfully.",
                "transaction_id": transaction.transaction_id,
                "data": InventoryTransactionSerializer(transaction).data,
            }, status=status.HTTP_201_CREATED)
        except serializers.ValidationError as exc:
            return Response({"success": False, "errors": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Stock in failed")
            return Response({"success": False, "message": "Unable to record stock in."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class InventoryStockOutAPIView(APIView):
    """
    POST: Add stock out transaction (remove from inventory)
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data.copy()
        data["transaction_type"] = InventoryTransaction.TRANSACTION_TYPE_OUT
        serializer = InventoryTransactionSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
            transaction = serializer.save()
            return Response({
                "success": True,
                "message": "Stock out recorded successfully.",
                "transaction_id": transaction.transaction_id,
                "data": InventoryTransactionSerializer(transaction).data,
            }, status=status.HTTP_201_CREATED)
        except serializers.ValidationError as exc:
            return Response({"success": False, "errors": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Stock out failed")
            return Response({"success": False, "message": "Unable to record stock out."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
# --- Inventory Summary API ---
class InventorySummaryAPIView(APIView):
    """
    GET: Get current inventory summary for all products/batches
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Optionally filter by product or batch
        product_id = request.query_params.get("product_id")
        batch_id = request.query_params.get("batch_id")

        transactions = InventoryTransaction.objects.all()
        if product_id:
            transactions = transactions.filter(product_id=product_id)
        if batch_id:
            transactions = transactions.filter(batch_id=batch_id)

        # Group by product and batch, sum in and out
        summary = (
            transactions.values("product_id", "batch_id")
            .annotate(
                product_name=F("product__product_name"),
                batch_name=F("batch__batch_name"),
                stock_in=Sum("quantity", filter=Q(transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN)),
                stock_out=Sum("quantity", filter=Q(transaction_type=InventoryTransaction.TRANSACTION_TYPE_OUT)),
            )
        )

        result = []
        for entry in summary:
            stock_in = entry["stock_in"] or 0
            stock_out = entry["stock_out"] or 0
            current_stock = stock_in - stock_out
            result.append({
                "product_id": entry["product_id"],
                "product_name": entry["product_name"],
                "batch_id": entry["batch_id"],
                "batch_name": entry["batch_name"],
                "stock_in": stock_in,
                "stock_out": stock_out,
                "current_stock": current_stock,
            })

        return Response({
            "success": True,
            "count": len(result),
            "data": result,
        }, status=status.HTTP_200_OK)