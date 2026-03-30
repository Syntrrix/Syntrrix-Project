from django.db.models import Q, F
from django.db.models import Sum
from django.db.models import Sum, F, ExpressionWrapper, DecimalField
import logging
import os
import uuid
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    User, UserRole, Supplier, Product, Batch, ProductPurchase, ProductPurchaseItem, SupplierPayment, InventoryTransaction,
    Customer, CustomerCart, CustomerPurchase, CustomerPurchaseItem, CustomerPayment, Category
)
from .permissions import IsAdmin, IsSeller
from .serializers import (
    BuyerRegistrationSerializer,
    LoginSerializer,
    SellerRegistrationSerializer,
    UserDetailSerializer,
    SupplierSerializer,
    ProductSerializer,
    BatchSerializer,
    BatchListSerializer,
    ProductPurchaseSerializer,
    ProductPurchaseItemSerializer,
    SupplierPaymentSerializer,
    InventoryTransactionSerializer,
    CustomerSerializer,
    ProductListSerializer,
    CustomerCartSerializer,
    CustomerPurchaseSerializer,
    CustomerPurchaseItemSerializer,
    CustomerPaymentSerializer,
    CategorySerializer,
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


class CategoryAPIView(APIView):
    """
    POST: add category (authenticated seller only)
    GET: list categories for authenticated seller, or get specific category by category_id
    PATCH: update category (authenticated seller only)
    DELETE: delete category (authenticated seller only)
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """
        Add a new category.
        
        The seller_user_id can be obtained from:
        1. The authenticated user's session (request.user.id)
        2. Or explicitly provided in the request data
        
        If seller_user_id is provided in the request, it will be used.
        Otherwise, the authenticated user's ID will be used.
        """
        data = request.data.copy()

        # If seller_user is not provided, use the authenticated user's ID
        if "seller_user" not in data and request.user.id:
            data["seller_user"] = request.user.id

        # Check if category with same name and seller already exists (case-insensitive)
        category_name = data.get('category_name', '').strip()
        seller_user_id = data.get('seller_user')
        
        if category_name and seller_user_id:
            existing_category = Category.objects.filter(
                category_name__iexact=category_name,
                seller_user_id=seller_user_id
            ).first()
            if existing_category:
                return Response(
                    {
                        "success": False,
                        "message": f"Category '{existing_category.category_name}' already exists for this seller.",
                        "category_id": existing_category.category_id,
                        "data": CategorySerializer(existing_category).data,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = CategorySerializer(data=data, context={'seller_user': request.user})
        try:
            serializer.is_valid(raise_exception=True)
            category = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Category added successfully.",
                    "category_id": category.category_id,
                    "data": CategorySerializer(category).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Category creation failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to add category at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """
        Get categories for the authenticated seller.
        
        Query params:
        - category_id (optional): Get a specific category by ID
        - seller_user (optional): Filter by seller_user ID (defaults to authenticated user)
        
        If category_id is provided, returns a single category.
        Otherwise, returns all categories for the seller.
        """
        category_id = request.query_params.get("category_id")
        seller_user_id = request.query_params.get("seller_user") or request.user.id
        
        try:
            if category_id:
                # Get specific category
                category = Category.objects.get(
                    category_id=category_id,
                    seller_user_id=seller_user_id
                )
                return Response(
                    {
                        "success": True,
                        "data": CategorySerializer(category).data,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                # Get all categories for the seller
                categories = Category.objects.filter(
                    seller_user_id=seller_user_id
                ).order_by("category_name")
                
                data = CategorySerializer(categories, many=True).data
                return Response(
                    {
                        "success": True,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
        except Category.DoesNotExist:
            return Response(
                {"success": False, "message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch categories")
            return Response(
                {
                    "success": False,
                    "message": "Unable to fetch categories at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        """
        Update an existing category (partial update).
        
        Query params:
        - category_id (required): The ID of the category to update
        
        Body: Fields to update (category_name, description)
        """
        category_id = request.query_params.get("category_id")
        
        if not category_id:
            return Response(
                {"success": False, "message": "category_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            # Get the category and verify ownership
            category = Category.objects.get(
                category_id=category_id,
                seller_user=request.user
            )
            
            # Prevent changing seller_user
            data = request.data.copy()
            data.pop("seller_user", None)
            
            # Check for duplicate category name if updating name
            new_category_name = data.get('category_name', '').strip()
            if new_category_name and new_category_name.lower() != category.category_name.lower():
                existing_category = Category.objects.filter(
                    category_name__iexact=new_category_name,
                    seller_user=request.user
                ).exclude(category_id=category_id).first()
                if existing_category:
                    return Response(
                        {
                            "success": False,
                            "message": f"Category '{existing_category.category_name}' already exists.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            
            serializer = CategorySerializer(category, data=data, partial=True)
            serializer.is_valid(raise_exception=True)
            updated_category = serializer.save()
            
            return Response(
                {
                    "success": True,
                    "message": "Category updated successfully.",
                    "data": CategorySerializer(updated_category).data,
                },
                status=status.HTTP_200_OK,
            )
        except Category.DoesNotExist:
            return Response(
                {"success": False, "message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Category update failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to update category at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request):
        """
        Delete a category.
        
        Query params:
        - category_id (required): The ID of the category to delete
        """
        category_id = request.query_params.get("category_id")
        
        if not category_id:
            return Response(
                {"success": False, "message": "category_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            # Get the category and verify ownership
            category = Category.objects.get(
                category_id=category_id,
                seller_user=request.user
            )
            
            category_name = category.category_name
            category.delete()
            
            return Response(
                {
                    "success": True,
                    "message": f"Category '{category_name}' deleted successfully.",
                },
                status=status.HTTP_200_OK,
            )
        except Category.DoesNotExist:
            return Response(
                {"success": False, "message": "Category not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Category deletion failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to delete category at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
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

    # def get_permissions(self):
    #     if self.request.method == "GET":
    #         return [AllowAny()]
    #     return [IsAdmin()]

    def post(self, request):
        """
        Add a new product.
        If initial_quantity is provided, also creates an inventory transaction (stock in)
        and sets the minimum_stock_alert to the initial quantity.
        """
        from datetime import date
        
        product_name = request.data.get('product_name', '').strip()
        seller_user_id = request.data.get('seller_user')
        initial_quantity = request.data.get('initial_quantity')  # Optional field for direct stock in
        
        if not product_name:
            return Response(
                {
                    "success": False,
                    "message": "Product name is required.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not seller_user_id:
            return Response(
                {
                    "success": False,
                    "message": "seller_user (seller's user id) is required.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Check if product with same name and seller already exists (case-insensitive)
        existing_product = Product.objects.filter(
            product_name__iexact=product_name,
            seller_user_id=seller_user_id
        ).first()
        if existing_product:
            return Response(
                {
                    "success": False,
                    "message": f"Product '{existing_product.product_name}' already exists for this seller with ID {existing_product.product_id}.",
                    "product_id": existing_product.product_id,
                    "data": ProductSerializer(existing_product).data,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        serializer = ProductSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            product = serializer.save()
            
            inventory_transaction = None
            # If initial_quantity is provided, create an inventory transaction
            if initial_quantity and int(initial_quantity) > 0:
                quantity = int(initial_quantity)
                
                # Set minimum_stock_alert to the initial quantity
                product.minimum_stock_alert = quantity
                product.save(update_fields=['minimum_stock_alert'])
                
                # Create inventory transaction for direct stock in
                inventory_transaction = InventoryTransaction.objects.create(
                    product=product,
                    batch_name="",  # No batch name for direct product creation
                    quantity=quantity,
                    transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN,
                    reason="Initial stock from product creation",
                    reference_id=f"PRODUCT-{product.product_id}",
                    date=date.today(),
                )
            
            response_data = {
                "success": True,
                "message": "Product added successfully.",
                "product_id": product.product_id,
                "data": ProductSerializer(product).data,
            }
            
            if inventory_transaction:
                response_data["inventory_transaction_id"] = inventory_transaction.transaction_id
                response_data["initial_stock_added"] = inventory_transaction.quantity
            
            return Response(response_data, status=status.HTTP_201_CREATED)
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
        """Get all products, optionally filter by seller_user."""
        seller_user_id = request.query_params.get('seller_user')
        products = Product.objects.all()
        if seller_user_id:
            products = products.filter(seller_user_id=seller_user_id)
        products = products.order_by("-created_at")
        data = ProductSerializer(products, many=True).data
        return Response(
            {"success": True, "count": len(data), "data": data},
            status=status.HTTP_200_OK,
        )

    def patch(self, request):
        """
        Update an existing product.
        Allows editing mrp, sale_price, purchase_price, gst, category, brand, unit, etc.
        Requires product_id in request data.
        """
        product_id = request.data.get('product_id')
        if not product_id:
            return Response(
                {
                    "success": False,
                    "message": "product_id is required.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            product = Product.objects.get(product_id=product_id)
        except Product.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": f"Product with ID {product_id} not found.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # Fields that can be updated
        updatable_fields = [
            'product_name', 'category', 'brand', 'unit', 'sale_price', 'mrp',
            'purchase_price', 'gst', 'minimum_stock_alert', 'description'
        ]
        
        update_data = {}
        for field in updatable_fields:
            if field in request.data:
                update_data[field] = request.data[field]
        
        if not update_data:
            return Response(
                {
                    "success": False,
                    "message": "No valid fields provided for update.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        serializer = ProductSerializer(product, data=update_data, partial=True)
        try:
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Product updated successfully.",
                    "data": ProductSerializer(product).data,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as exc:
            logger.exception("Product update failed")
            return Response(
                {
                    "success": False,
                    "message": str(exc),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )





class SupplierPurchaseHistoryAPIView(APIView):
    """
    POST: add purchase record (seller only)
    GET: get purchase history by supplier_id (authenticated users)
    
    When a purchase is created, batches are automatically created/updated for each line item.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSeller()]
        return [IsAuthenticated()]

    def post(self, request):
        """
        Add a new purchase record (seller only).
        Accepts multiple line items in 'items' field.
        If a product in the line item does not exist, create it with the provided details.
        Automatically creates/updates batches for each line item.
        """
        from datetime import datetime
        # Handle multipart/form-data properly - request.data is QueryDict for multipart
        # For QueryDict, use .get() method which returns single values
        # For regular dict, use as-is
        try:
            # Check if it's a QueryDict (multipart form data)
            from django.http import QueryDict
            if isinstance(request.data, QueryDict):
                # QueryDict - extract values using .get() to get single values
                data = {
                    'supplier': request.data.get('supplier'),
                    'invoice_number': request.data.get('invoice_number'),
                    'invoice_date': request.data.get('invoice_date'),
                    'items': request.data.get('items'),  # This will be a JSON string
                }
            else:
                # Regular dict
                data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data) if request.data else {}
        except Exception as e:
            logger.exception(f"Error processing request data: {str(e)}")
            return Response(
                {"success": False, "message": f"Error processing request data: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Handle invoice file upload (store and pass path as string to serializer)
        uploaded_invoice = request.FILES.get("invoice_file")
        invoice_file_path = None
        if uploaded_invoice:
            try:
                # Build a safe, unique path under invoices/ folder
                # Files will be saved to MEDIA_ROOT/invoices/ (e.g., /etc/nginx/sites-available/backend/media/invoices/filename.pdf)
                ext = os.path.splitext(uploaded_invoice.name)[1] or ""
                filename = f"invoices/{uuid.uuid4().hex}{ext}"
                
                # Ensure invoices directory exists in MEDIA_ROOT
                if settings.MEDIA_ROOT:
                    invoices_dir = os.path.join(settings.MEDIA_ROOT, 'invoices')
                    if not os.path.exists(invoices_dir):
                        os.makedirs(invoices_dir, exist_ok=True)
                        logger.info(f"Created invoices directory: {invoices_dir}")
                    else:
                        logger.info(f"Invoices directory already exists: {invoices_dir}")
                
                # default_storage.save() saves to MEDIA_ROOT/invoices/filename, returns relative path
                # The file will be saved at: MEDIA_ROOT/invoices/{uuid}.pdf
                saved_path = default_storage.save(filename, ContentFile(uploaded_invoice.read()))
                
                # Log the actual save location for verification
                full_path = os.path.join(settings.MEDIA_ROOT, saved_path) if settings.MEDIA_ROOT else saved_path
                logger.info(f"Invoice file saved successfully. Relative path: {saved_path}, Full path: {full_path}")
                
                # Verify file exists
                if os.path.exists(full_path):
                    logger.info(f"Invoice file verified at: {full_path}")
                else:
                    logger.warning(f"Invoice file not found at expected path: {full_path}")
                
                # Store path as /media/invoices/filename.pdf for easy URL construction
                # saved_path will be "invoices/filename.pdf", stored as "/media/invoices/filename.pdf"
                invoice_file_path = f"/media/{saved_path}"
            except Exception as e:
                logger.exception(f"Error saving invoice file: {str(e)}")
                import traceback
                error_trace = traceback.format_exc()
                logger.error(f"Invoice file save traceback: {error_trace}")
                return Response(
                    {"success": False, "message": f"Error saving invoice file: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

        supplier_id = data.get("supplier")
        if not supplier_id:
            return Response({"success": False, "message": "supplier is required."}, status=status.HTTP_400_BAD_REQUEST)
        
        # Convert supplier_id to int if it's a string
        try:
            supplier_id = int(supplier_id)
        except (ValueError, TypeError):
            return Response({"success": False, "message": "Invalid supplier ID."}, status=status.HTTP_400_BAD_REQUEST)

        items = data.get('items', [])
        # If items is a string (from JSON), parse it
        import json
        if isinstance(items, str):
            try:
                items = json.loads(items)
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode error for items: {str(e)}")
                return Response({"success": False, "message": f"Invalid items format: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)
            except Exception as e:
                logger.error(f"Error parsing items: {str(e)}")
                return Response({"success": False, "message": "Invalid items format."}, status=status.HTTP_400_BAD_REQUEST)
        
        # Ensure items is a list
        if not isinstance(items, list):
            logger.error(f"Items is not a list, type: {type(items)}, value: {items}")
            return Response({"success": False, "message": "Items must be a list."}, status=status.HTTP_400_BAD_REQUEST)
        
        new_items = []
        created_batches = []
        
        for item in items:
            product_id = item.get('product') or item.get('product_id')
            product_name = item.get('product_name')
            seller_user_id = request.user.id if hasattr(request, 'user') and request.user else None
            batch_name = item.get('batch_name') or item.get('batch') or ''
            expiry_date = item.get('expiry_date')
            manufacturing_date = item.get('manufacturing_date')
            
            # Try to get product by id or name and seller
            product = None
            if product_id:
                try:
                    product = Product.objects.get(product_id=product_id)
                except Product.DoesNotExist:
                    product = None
            if not product and product_name and seller_user_id:
                # Try to get by name (case-insensitive) and seller
                product = Product.objects.filter(product_name__iexact=product_name, seller_user_id=seller_user_id).first()
            if not product and product_name and seller_user_id:
                # Create new product with required fields
                product_fields = {
                    'product_name': product_name,
                    'seller_user_id': seller_user_id,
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
                
                # Handle batch creation/update
                if batch_name:
                    # Parse expiry_date if string
                    parsed_expiry = None
                    if expiry_date:
                        if isinstance(expiry_date, str):
                            try:
                                parsed_expiry = datetime.strptime(expiry_date, '%Y-%m-%d').date()
                            except ValueError:
                                parsed_expiry = None
                        else:
                            parsed_expiry = expiry_date
                    
                    # Parse manufacturing_date if string
                    parsed_mfg = None
                    if manufacturing_date:
                        if isinstance(manufacturing_date, str):
                            try:
                                parsed_mfg = datetime.strptime(manufacturing_date, '%Y-%m-%d').date()
                            except ValueError:
                                parsed_mfg = None
                        else:
                            parsed_mfg = manufacturing_date
                    
                    # Check if batch already exists
                    existing_batch = Batch.objects.filter(
                        batch_name__iexact=batch_name,
                        product=product,
                        supplier_id=supplier_id
                    ).first()
                    
                    quantity = int(item.get('quantity', 0))
                    
                    if existing_batch:
                        # Update existing batch - add quantity
                        existing_batch.initial_quantity = (existing_batch.initial_quantity or 0) + quantity
                        existing_batch.available_quantity = (existing_batch.available_quantity or 0) + quantity
                        if parsed_expiry and (not existing_batch.expiry_date or parsed_expiry < existing_batch.expiry_date):
                            existing_batch.expiry_date = parsed_expiry
                        if item.get('purchase_price'):
                            existing_batch.purchase_price = item.get('purchase_price')
                        if item.get('selling_price'):
                            existing_batch.selling_price = item.get('selling_price')
                        if item.get('mrp'):
                            existing_batch.mrp = item.get('mrp')
                        existing_batch.save()
                        item['batch'] = existing_batch.batch_id
                        created_batches.append({
                            "batch_id": existing_batch.batch_id,
                            "batch_name": existing_batch.batch_name,
                            "action": "updated",
                            "quantity_added": quantity,
                        })
                    else:
                        # Create new batch
                        new_batch = Batch.objects.create(
                            batch_name=batch_name,
                            product=product,
                            supplier_id=supplier_id,
                            expiry_date=parsed_expiry,
                            manufacturing_date=parsed_mfg,
                            purchase_price=item.get('purchase_price'),
                            selling_price=item.get('selling_price'),
                            mrp=item.get('mrp'),
                            initial_quantity=quantity,
                            available_quantity=quantity,
                        )
                        item['batch'] = new_batch.batch_id
                        created_batches.append({
                            "batch_id": new_batch.batch_id,
                            "batch_name": new_batch.batch_name,
                            "action": "created",
                            "quantity": quantity,
                        })
                    
                    item['batch_name'] = batch_name
                    item['expiry_date'] = parsed_expiry
            
            # Handle 'batch' key conversion for backward compatibility
            if 'batch' in item and not isinstance(item.get('batch'), int):
                item['batch_name'] = item.pop('batch')
            
            new_items.append(item)

        # Build a clean payload dict (avoid QueryDict quirks with lists)
        payload = {
            "supplier": supplier_id,
            "invoice_number": data.get("invoice_number"),
            "invoice_date": data.get("invoice_date"),
            "items": new_items,
        }
        # Add invoice_file path if it was saved
        if invoice_file_path:
            payload["invoice_file"] = invoice_file_path

        serializer = ProductPurchaseSerializer(data=payload, context={'request': request})
        try:
            serializer.is_valid(raise_exception=True)
            purchase = serializer.save()
            
            response_data = {
                "success": True,
                "message": "Purchase record added successfully.",
                "product_purchase_id": purchase.product_purchase_id,
                "data": ProductPurchaseSerializer(purchase, context={'request': request}).data,
            }
            
            if created_batches:
                response_data["batches"] = created_batches
            
            return Response(response_data, status=status.HTTP_201_CREATED)
        except serializers.ValidationError as exc:
            logger.exception(f"Purchase validation error: {exc.detail}")
            return Response(
                {"success": False, "errors": exc.detail, "message": "Validation failed. Please check your input."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            logger.exception(f"Purchase record creation failed: {str(e)}")
            import traceback
            error_trace = traceback.format_exc()
            logger.error(f"Full traceback: {error_trace}")
            return Response(
                {
                    "success": False,
                    "message": f"Unable to add purchase record at the moment. Error: {str(e)}",
                    "error_details": str(e) if settings.DEBUG else None,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """
        Get all purchase records for a specific supplier, or all purchases for the authenticated seller's suppliers if supplier_id is not provided.
        """
        supplier_id = request.query_params.get("supplier_id")

        try:
            # Get all suppliers for the authenticated seller
            seller_suppliers = Supplier.objects.filter(seller_user=request.user)
            seller_supplier_ids = list(seller_suppliers.values_list('supplier_id', flat=True))
            
            if supplier_id:
                # Verify supplier exists and belongs to the seller
                try:
                    supplier = Supplier.objects.get(supplier_id=supplier_id, seller_user=request.user)
                except Supplier.DoesNotExist:
                    return Response(
                        {"success": False, "message": "Supplier not found or you don't have access to it."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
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
                # Return all purchases for suppliers belonging to the authenticated seller
                purchases = (
                    ProductPurchase.objects.filter(supplier_id__in=seller_supplier_ids)
                    .order_by("-invoice_date", "-created_at")
                )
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

    def patch(self, request):
        """
        Edit a purchase item (batch and quantity).
        Updates the associated batch quantities accordingly.
        
        Per API Documentation:
        - batch_id: Optional - New batch ID (changes batch assignment)
          If provided and same as current batch_id, syncs batch_name from batch table
        - quantity: Optional - New quantity (updates batch available quantity)
        - purchase_price, selling_price, mrp, gst: Optional - Update pricing fields
        
        Request body:
        {
            "item_id": 123,
            "batch_id": 456,  # Optional - change batch assignment or sync batch_name if same
            "quantity": 10,  # Optional - change quantity
            "purchase_price": 100.00,  # Optional
            "selling_price": 120.00,  # Optional
            "mrp": 150.00,  # Optional
            "gst": 18.00  # Optional
        }
        """
        item_id = request.data.get('item_id')
        if not item_id:
            return Response(
                {"success": False, "message": "item_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            item = ProductPurchaseItem.objects.get(item_id=item_id)
        except ProductPurchaseItem.DoesNotExist:
            return Response(
                {"success": False, "message": f"Purchase item with ID {item_id} not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.exception(f"Error fetching purchase item {item_id}")
            return Response(
                {"success": False, "message": f"Error fetching purchase item: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        old_batch = item.batch
        old_quantity = item.quantity
        
        # Track what was updated
        updated_fields = []

        # Handle batch change
        # Check if batch_id was explicitly provided (not None, not empty string)
        # We need to distinguish between "not provided" and "provided but None/0/empty"
        batch_id_provided = 'batch_id' in request.data
        new_batch_id = None  # Initialize to None
        
        if batch_id_provided:
            new_batch_id_raw = request.data.get('batch_id')
            
            # Check if batch_id was provided but is None, empty string, or 0
            if new_batch_id_raw is None or new_batch_id_raw == '':
                return Response(
                    {"success": False, "message": "batch_id must be a valid positive integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Convert to int for consistent comparison
            try:
                new_batch_id = int(new_batch_id_raw)
            except (ValueError, TypeError):
                return Response(
                    {"success": False, "message": "batch_id must be a valid integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Validate batch_id is positive (0 is not a valid batch_id)
            if new_batch_id <= 0:
                return Response(
                    {"success": False, "message": "batch_id must be a positive integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        
        # Process batch_id if it was provided and valid
        if new_batch_id is not None:
            old_batch_id = old_batch.batch_id if old_batch else None
            
            # Check if batch_id actually changed
            if new_batch_id != old_batch_id:
                # Batch ID changed - assign to new batch
                try:
                    new_batch = Batch.objects.get(batch_id=new_batch_id)
                except Batch.DoesNotExist:
                    return Response(
                        {"success": False, "message": f"Batch with ID {new_batch_id} not found."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                
                # Restore quantity to old batch if exists
                if old_batch:
                    try:
                        old_batch.available_quantity -= old_quantity
                        old_batch.save(update_fields=['available_quantity'])
                    except Exception as e:
                        logger.exception(f"Error updating old batch {old_batch.batch_id} quantity")
                        return Response(
                            {"success": False, "message": f"Error updating old batch quantity: {str(e)}"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                
                # Add quantity to new batch
                try:
                    new_batch.available_quantity += item.quantity
                    new_batch.save(update_fields=['available_quantity'])
                except Exception as e:
                    logger.exception(f"Error updating new batch {new_batch_id} quantity")
                    return Response(
                        {"success": False, "message": f"Error updating new batch quantity: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
                
                item.batch = new_batch
                item.batch_name = new_batch.batch_name
                updated_fields.append('batch')
            else:
                # Batch ID didn't change - sync batch_name from batch table
                # This handles cases where batch table's batch_name was updated separately
                # We ALWAYS sync batch_name when batch_id is provided, even if it appears unchanged
                # This ensures product_purchase_item.batch_name stays in sync with batch.batch_name
                
                # Ensure we have access to the batch object
                if item.batch:
                    # Item has a batch - refresh it to get latest batch_name from database
                    item.batch.refresh_from_db()
                    item.batch_name = item.batch.batch_name
                    # Always add batch_name to updated_fields when batch_id is provided
                    # This ensures we never get "No valid fields provided" error
                    updated_fields.append('batch_name')
                else:
                    # Item has no batch assigned but batch_id was provided
                    # Try to load the batch from the provided batch_id and assign it
                    try:
                        batch_to_assign = Batch.objects.get(batch_id=new_batch_id)
                        # Assign batch to item
                        item.batch = batch_to_assign
                        item.batch_name = batch_to_assign.batch_name
                        updated_fields.append('batch')
                        updated_fields.append('batch_name')
                    except Batch.DoesNotExist:
                        return Response(
                            {"success": False, "message": f"Batch with ID {new_batch_id} not found. Cannot sync batch name."},
                            status=status.HTTP_404_NOT_FOUND,
                        )

        # Handle quantity change
        new_quantity = request.data.get('quantity')
        if new_quantity is not None:
            try:
                new_quantity = int(new_quantity)
            except (ValueError, TypeError):
                return Response(
                    {"success": False, "message": "quantity must be a valid integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            if new_quantity <= 0:
                return Response(
                    {"success": False, "message": "Quantity must be greater than 0."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            if new_quantity != old_quantity:
                quantity_diff = new_quantity - old_quantity
                
                # Update batch quantity
                current_batch = item.batch
                if current_batch:
                    # Check if reducing quantity below what's available
                    if quantity_diff < 0 and current_batch.available_quantity < abs(quantity_diff):
                        return Response(
                            {
                                "success": False,
                                "message": f"Cannot reduce quantity. Some stock has already been sold. Batch available: {current_batch.available_quantity}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    
                    try:
                        current_batch.available_quantity += quantity_diff
                        current_batch.save(update_fields=['available_quantity'])
                    except Exception as e:
                        logger.exception(f"Error updating batch {current_batch.batch_id} quantity")
                        return Response(
                            {"success": False, "message": f"Error updating batch quantity: {str(e)}"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        )
                
                item.quantity = new_quantity
                updated_fields.append('quantity')
            # Note: If quantity is provided but hasn't changed, we don't add it to updated_fields
            # This is intentional - only actual changes are tracked

        # Handle other optional fields
        if 'purchase_price' in request.data:
            item.purchase_price = request.data['purchase_price']
            updated_fields.append('purchase_price')
        
        if 'selling_price' in request.data:
            item.selling_price = request.data['selling_price']
            updated_fields.append('selling_price')
        
        if 'mrp' in request.data:
            item.mrp = request.data['mrp']
            updated_fields.append('mrp')
        
        if 'gst' in request.data:
            item.gst = request.data['gst']
            updated_fields.append('gst')

        # Check if any fields were actually updated
        if not updated_fields:
            # Provide more descriptive error message with debug info
            provided_fields = []
            field_values = {}
            for k in ['batch_id', 'quantity', 'purchase_price', 'selling_price', 'mrp', 'gst']:
                if k in request.data:
                    provided_fields.append(k)
                    field_values[k] = request.data[k]
            
            error_msg = "No valid fields provided for update."
            if provided_fields:
                error_msg = (
                    f"No valid changes detected. Provided fields: {', '.join(provided_fields)}. "
                    f"Values: {field_values}. "
                    f"All provided values match current values, or no changes were made. "
                    f"Current item batch_id: {old_batch.batch_id if old_batch else None}, quantity: {old_quantity}"
                )
            else:
                error_msg = (
                    "No valid fields provided for update. At least one of: batch_id, quantity, "
                    "purchase_price, selling_price, mrp, or gst must be provided."
                )
            
            return Response(
                {"success": False, "message": error_msg},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            item.save()
        except Exception as e:
            logger.exception(f"Error saving purchase item {item_id}")
            return Response(
                {"success": False, "message": f"Error saving purchase item: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        try:
            response_data = ProductPurchaseItemSerializer(item).data
        except Exception as e:
            logger.exception(f"Error serializing purchase item {item_id}")
            return Response(
                {"success": False, "message": f"Error serializing purchase item: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "success": True,
                "message": f"Purchase item updated successfully. Updated fields: {', '.join(updated_fields)}",
                "data": response_data,
            },
            status=status.HTTP_200_OK,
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
        try:
            # Handle multipart/form-data properly - request.data is QueryDict for multipart
            data = {}
            if request.data:
                if hasattr(request.data, 'dict'):
                    # QueryDict - convert to regular dict
                    data = dict(request.data)
                elif hasattr(request.data, 'copy'):
                    data = request.data.copy()
                else:
                    data = dict(request.data)
            
            # Handle payment proof file upload
            uploaded_proof = request.FILES.get("payment_proof_file")
            payment_proof_path = None
            if uploaded_proof:
                try:
                    # Validate file extension
                    allowed_extensions = ['.pdf', '.jpg', '.jpeg', '.png']
                    ext = os.path.splitext(uploaded_proof.name)[1].lower()
                    if ext not in allowed_extensions:
                        return Response(
                            {"success": False, "message": f"Invalid file type. Allowed types: PDF, JPG, JPEG, PNG"},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    
                    # Build a safe, unique path under proof/ folder
                    filename = f"proof/{uuid.uuid4().hex}{ext}"
                    
                    # Ensure proof directory exists in MEDIA_ROOT
                    if settings.MEDIA_ROOT:
                        proof_dir = os.path.join(settings.MEDIA_ROOT, 'proof')
                        if not os.path.exists(proof_dir):
                            os.makedirs(proof_dir, exist_ok=True)
                            logger.info(f"Created proof directory: {proof_dir}")
                    
                    # Save the file
                    saved_path = default_storage.save(filename, ContentFile(uploaded_proof.read()))
                    
                    # Log the actual save location for verification
                    full_path = os.path.join(settings.MEDIA_ROOT, saved_path) if settings.MEDIA_ROOT else saved_path
                    logger.info(f"Payment proof file saved successfully. Relative path: {saved_path}, Full path: {full_path}")
                    
                    # Verify file exists
                    if os.path.exists(full_path):
                        logger.info(f"Payment proof file verified at: {full_path}")
                    else:
                        logger.warning(f"Payment proof file not found at expected path: {full_path}")
                    
                    # Store path as /media/proof/filename.ext
                    payment_proof_path = f"/media/{saved_path}"
                except Exception as e:
                    logger.exception(f"Error saving payment proof file: {str(e)}")
                    import traceback
                    error_trace = traceback.format_exc()
                    logger.error(f"Payment proof file save traceback: {error_trace}")
                    return Response(
                        {"success": False, "message": f"Error saving payment proof file: {str(e)}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )
            
            # Add payment_proof_file path if it was saved
            if payment_proof_path:
                data["payment_proof_file"] = payment_proof_path
            
            serializer = SupplierPaymentSerializer(data=data)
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
        except Exception as e:
            logger.exception(f"Payment record creation failed: {str(e)}")
            return Response(
                {
                    "success": False,
                    "message": f"Unable to add payment record at the moment. Error: {str(e)}",
                    "error_details": str(e) if settings.DEBUG else None,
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
                # Fetch all purchases for this supplier (with items for amount calculation)
                purchases = (
                    ProductPurchase.objects.select_related("supplier")
                    .prefetch_related("items")
                    .filter(supplier_id=supplier_id)
                    .order_by("-invoice_date", "-created_at")
                )
                # Build response with payment status and per-invoice totals
                data = []
                for purchase in purchases:
                    # Sum all payments done for this purchase
                    payment_agg = SupplierPayment.objects.filter(
                        product_purchase_id=purchase.product_purchase_id
                    ).aggregate(total_paid=Sum("amount"))
                    total_paid = float(payment_agg["total_paid"] or 0)
                    # If items exist, get batch_name from first item
                    batch_name = None
                    total_amount = 0
                    if hasattr(purchase, "items"):
                        items_qs = purchase.items.all()
                        if items_qs.exists():
                            # Use first item's batch_name for display
                            batch_name = items_qs.first().batch_name
                            # Calculate total amount from all items
                            for item in items_qs:
                                purchase_price = float(item.purchase_price or 0)
                                quantity = float(item.quantity or 0)
                                gst = float(item.gst or 0)
                                line_total = purchase_price * quantity * (1 + gst / 100)
                                total_amount += line_total

                    # Calculate outstanding amount and payment status
                    outstanding = max(total_amount - total_paid, 0)
                    if total_amount <= 0:
                        payment_status = "pending"
                    elif outstanding <= 0:
                        payment_status = "received"
                    else:
                        payment_status = "partial"
                    purchase_data = {
                        "product_purchase_id": purchase.product_purchase_id,
                        "supplier_id": purchase.supplier.supplier_id,
                        "supplier_name": purchase.supplier.supplier_name,
                        "invoice_number": purchase.invoice_number,
                        "invoice_date": purchase.invoice_date,
                        "batch_name": batch_name,
                        "total_amount": round(total_amount, 2),
                        "paid_amount": round(total_paid, 2),
                        "outstanding_amount": round(outstanding, 2),
                        "payment_status": payment_status,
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
                # Fetch all purchases for all suppliers (with items for amount calculation)
                purchases = (
                    ProductPurchase.objects.select_related("supplier")
                    .prefetch_related("items")
                    .all()
                    .order_by("-invoice_date", "-created_at")
                )
                data = []
                for purchase in purchases:
                    payment_agg = SupplierPayment.objects.filter(
                        product_purchase_id=purchase.product_purchase_id
                    ).aggregate(total_paid=Sum("amount"))
                    total_paid = float(payment_agg["total_paid"] or 0)
                    batch_name = None
                    total_amount = 0
                    if hasattr(purchase, "items"):
                        items_qs = purchase.items.all()
                        if items_qs.exists():
                            batch_name = items_qs.first().batch_name
                            for item in items_qs:
                                purchase_price = float(item.purchase_price or 0)
                                quantity = float(item.quantity or 0)
                                gst = float(item.gst or 0)
                                line_total = purchase_price * quantity * (1 + gst / 100)
                                total_amount += line_total

                    outstanding = max(total_amount - total_paid, 0)
                    if total_amount <= 0:
                        payment_status = "pending"
                    elif outstanding <= 0:
                        payment_status = "received"
                    else:
                        payment_status = "partial"
                    purchase_data = {
                        "product_purchase_id": purchase.product_purchase_id,
                        "supplier_id": purchase.supplier.supplier_id,
                        "supplier_name": purchase.supplier.supplier_name,
                        "invoice_number": purchase.invoice_number,
                        "invoice_date": purchase.invoice_date,
                        "batch_name": batch_name,
                        "total_amount": round(total_amount, 2),
                        "paid_amount": round(total_paid, 2),
                        "outstanding_amount": round(outstanding, 2),
                        "payment_status": payment_status,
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
    Only shows suppliers belonging to the logged-in seller.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        supplier_id = request.query_params.get("supplier_id")

        # Build supplier queryset - filter by logged-in seller
        suppliers = Supplier.objects.filter(seller_user=request.user)
        if supplier_id:
            suppliers = suppliers.filter(supplier_id=supplier_id)

        result = []
        for supplier in suppliers:
            # Get all purchases for this supplier
            purchases = supplier.purchases.all()
            # Sum total amount from all purchase items (including GST)
            total_amount = 0
            for purchase in purchases:
                items = purchase.items.all()
                for item in items:
                    purchase_price = float(item.purchase_price or 0)
                    quantity = float(item.quantity or 0)
                    gst = float(item.gst or 0)
                    line_total = purchase_price * quantity * (1 + gst / 100)
                    total_amount += line_total

            # Sum paid amount from all payments for this supplier
            paid_amount = SupplierPayment.objects.filter(
                product_purchase__supplier=supplier
            ).aggregate(total_paid=Sum('amount'))['total_paid'] or 0

            outstanding = max(total_amount - float(paid_amount), 0)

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


class SupplierOutstandingInvoiceDetailsAPIView(APIView):
    """
    GET: Get invoice details with payment status for a specific supplier
    Query param: supplier_id (required)
    Response: List of invoices with invoice_id, invoice_number, invoice_date, invoice_amount, paid_amount, outstanding_amount, payment_status
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        supplier_id = request.query_params.get("supplier_id")
        
        if not supplier_id:
            return Response(
                {"success": False, "message": "supplier_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            # Verify supplier exists and belongs to logged-in seller
            supplier = Supplier.objects.get(supplier_id=supplier_id, seller_user=request.user)
        except Supplier.DoesNotExist:
            return Response(
                {"success": False, "message": "Supplier not found or you don't have access to it."},
                status=status.HTTP_404_NOT_FOUND,
            )
        
        try:
            # Fetch all purchases for this supplier
            purchases = (
                ProductPurchase.objects.select_related("supplier")
                .prefetch_related("items")
                .filter(supplier_id=supplier_id)
                .order_by("-invoice_date", "-created_at")
            )
            
            invoice_data = []
            for purchase in purchases:
                # Calculate total invoice amount from purchase items
                total_amount = 0
                if hasattr(purchase, "items"):
                    items_qs = purchase.items.all()
                    for item in items_qs:
                        purchase_price = float(item.purchase_price or 0)
                        quantity = float(item.quantity or 0)
                        gst = float(item.gst or 0)
                        line_total = purchase_price * quantity * (1 + gst / 100)
                        total_amount += line_total
                
                # Sum all payments done for this purchase
                payment_agg = SupplierPayment.objects.filter(
                    product_purchase_id=purchase.product_purchase_id
                ).aggregate(total_paid=Sum("amount"))
                total_paid = float(payment_agg["total_paid"] or 0)
                
                # Calculate outstanding amount and payment status
                outstanding = max(total_amount - total_paid, 0)
                if total_amount <= 0:
                    payment_status = "pending"
                elif outstanding <= 0:
                    payment_status = "paid"
                else:
                    payment_status = "unpaid"
                
                invoice_data.append({
                    "invoice_id": purchase.product_purchase_id,
                    "invoice_number": purchase.invoice_number,
                    "invoice_date": purchase.invoice_date,
                    "invoice_amount": round(total_amount, 2),
                    "paid_amount": round(total_paid, 2),
                    "outstanding_amount": round(outstanding, 2),
                    "payment_status": payment_status,
                })
            
            return Response({
                "success": True,
                "supplier_id": supplier_id,
                "supplier_name": supplier.supplier_name,
                "count": len(invoice_data),
                "data": invoice_data,
            }, status=status.HTTP_200_OK)
        
        except Exception as e:
            logger.exception(f"Failed to fetch invoice details: {str(e)}")
            return Response(
                {
                    "success": False,
                    "message": "Unable to fetch invoice details at the moment.",
                    "error_details": str(e) if settings.DEBUG else None,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
    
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


class ProductBatchesAPIView(APIView):
    """
    GET: Get available batches for a specific product for selection (e.g., during cart operations).
    
    Query params:
        - product_id (required): The product to get batches for
        - min_quantity: Only show batches with at least this quantity available
    
    Returns batches ordered by expiry date (nearest first) for FIFO stock management.
    Only shows active, non-expired batches with available quantity > 0.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        product_id = request.query_params.get("product_id")
        min_quantity = request.query_params.get("min_quantity", 1)
        
        if not product_id:
            return Response(
                {"success": False, "message": "product_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            min_quantity = int(min_quantity)
        except ValueError:
            min_quantity = 1
        
        try:
            # Verify product exists
            product = Product.objects.get(product_id=product_id)
            
            # Get available batches
            from django.utils import timezone
            today = timezone.now().date()
            
            batches = Batch.objects.filter(
                product_id=product_id,
                is_active=True,
                available_quantity__gte=min_quantity
            ).filter(
                Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
            ).select_related('supplier').order_by(
                F('expiry_date').asc(nulls_last=True)
            )
            
            data = []
            for batch in batches:
                data.append({
                    "batch_id": batch.batch_id,
                    "batch_name": batch.batch_name,
                    "supplier_id": batch.supplier_id,
                    "supplier_name": batch.supplier.supplier_name if batch.supplier else None,
                    "expiry_date": batch.expiry_date,
                    "days_until_expiry": batch.days_until_expiry,
                    "available_quantity": batch.available_quantity,
                    "selling_price": batch.selling_price,
                    "mrp": batch.mrp,
                })
            
            return Response(
                {
                    "success": True,
                    "product_id": product.product_id,
                    "product_name": product.product_name,
                    "count": len(data),
                    "data": data,
                },
                status=status.HTTP_200_OK,
            )
        except Product.DoesNotExist:
            return Response(
                {"success": False, "message": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch product batches")
            return Response(
                {"success": False, "message": "Unable to fetch product batches at the moment."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StockOutBatchesAPIView(APIView):
    """
    GET: Get all batches that have been stocked in for Stock Out operations for a specific product.
    
    This API is specifically designed for Stock Out modal to populate batch dropdown.
    Returns all batches related to the selected product that have been stocked in (available_quantity > 0).
    
    Query params:
        - product_id (required): The product to get batches for
    
    Returns:
        - batch_id: Batch ID
        - batch_name: Batch name
        - available_quantity: Available quantity in the batch
        - expiry_date: Expiry date of the batch (if available)
    
    Returns all batches with available_quantity > 0, regardless of expiry status.
    Batches are ordered by expiry date (expired first, then by nearest expiry).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        product_id = request.query_params.get("product_id")
        
        if not product_id:
            return Response(
                {"success": False, "message": "product_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            product_id_int = int(product_id)
        except (ValueError, TypeError):
            return Response(
                {"success": False, "message": "Invalid product_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            # Verify product exists
            product = Product.objects.get(product_id=product_id_int)
            
            # Get all batches with available quantity > 0 (all batches that have been stocked in)
            # Order by expiry_date ascending (expired batches first), then by batch_name
            # Null expiry dates will be sorted last
            batches = Batch.objects.filter(
                product_id=product_id_int,
                is_active=True,
                available_quantity__gt=0
            ).order_by('expiry_date', 'batch_name')
            
            data = []
            for batch in batches:
                data.append({
                    "batch_id": batch.batch_id,
                    "batch_name": batch.batch_name,
                    "available_quantity": float(batch.available_quantity),
                    "expiry_date": batch.expiry_date.isoformat() if batch.expiry_date else None,
                })
            
            return Response(
                {
                    "success": True,
                    "product_id": product.product_id,
                    "product_name": product.product_name,
                    "count": len(data),
                    "data": data,
                },
                status=status.HTTP_200_OK,
            )
        except Product.DoesNotExist:
            return Response(
                {"success": False, "message": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch stock out batches")
            return Response(
                {"success": False, "message": "Unable to fetch stock out batches at the moment."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class InventoryBatchSummaryAPIView(APIView):
    """
    GET: Get batch-wise inventory summary with detailed stock information.
    
    Query params:
        - product_id: Filter by specific product
        - supplier_id: Filter by specific supplier
        - seller_user: Filter by seller
        - near_expiry_days: Show batches expiring within X days (default: 30)
        - low_stock_threshold: Consider batches with quantity below this as low stock (default: 10)
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        product_id = request.query_params.get("product_id")
        supplier_id = request.query_params.get("supplier_id")
        seller_user_id = request.query_params.get("seller_user") or request.user.id
        near_expiry_days = int(request.query_params.get("near_expiry_days", 30))
        low_stock_threshold = int(request.query_params.get("low_stock_threshold", 10))

        from django.utils import timezone
        today = timezone.now().date()
        near_expiry_date = today + timezone.timedelta(days=near_expiry_days)

        # Build queryset
        batches = Batch.objects.filter(
            product__seller_user_id=seller_user_id,
            is_active=True
        ).select_related('product', 'supplier')

        if product_id:
            batches = batches.filter(product_id=product_id)
        if supplier_id:
            batches = batches.filter(supplier_id=supplier_id)

        # Order by expiry date
        batches = batches.order_by(F('expiry_date').asc(nulls_last=True))

        summary = {
            "total_batches": 0,
            "total_quantity": 0,
            "expired_batches": 0,
            "near_expiry_batches": 0,
            "low_stock_batches": 0,
            "out_of_stock_batches": 0,
        }

        data = []
        for batch in batches:
            is_expired = batch.is_expired
            is_near_expiry = batch.expiry_date and batch.expiry_date <= near_expiry_date and not is_expired
            is_low_stock = batch.available_quantity < low_stock_threshold and batch.available_quantity > 0
            is_out_of_stock = batch.available_quantity <= 0

            summary["total_batches"] += 1
            summary["total_quantity"] += batch.available_quantity

            if is_expired:
                summary["expired_batches"] += 1
            if is_near_expiry:
                summary["near_expiry_batches"] += 1
            if is_low_stock:
                summary["low_stock_batches"] += 1
            if is_out_of_stock:
                summary["out_of_stock_batches"] += 1

            data.append({
                "batch_id": batch.batch_id,
                "batch_name": batch.batch_name,
                "product_id": batch.product_id,
                "product_name": batch.product.product_name,
                "supplier_id": batch.supplier_id,
                "supplier_name": batch.supplier.supplier_name if batch.supplier else None,
                "expiry_date": batch.expiry_date,
                "days_until_expiry": batch.days_until_expiry,
                "initial_quantity": batch.initial_quantity,
                "available_quantity": batch.available_quantity,
                "selling_price": batch.selling_price,
                "is_expired": is_expired,
                "is_near_expiry": is_near_expiry,
                "is_low_stock": is_low_stock,
                "is_out_of_stock": is_out_of_stock,
            })

        return Response({
            "success": True,
            "summary": summary,
            "count": len(data),
            "data": data,
        }, status=status.HTTP_200_OK)


class NearExpiryBatchesAPIView(APIView):
    """
    GET: Get batches that are expiring soon for proactive stock management.
    
    Query params:
        - days: Number of days to look ahead (default: 30)
        - seller_user: Filter by seller
        - product_id: Filter by specific product
        - in_stock_only: Only show batches with available quantity > 0 (default: True)
    
    Returns batches ordered by expiry date (most urgent first).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        days = int(request.query_params.get("days", 30))
        seller_user_id = request.query_params.get("seller_user") or request.user.id
        product_id = request.query_params.get("product_id")
        in_stock_only = request.query_params.get("in_stock_only", "true").lower() == "true"

        from django.utils import timezone
        today = timezone.now().date()
        expiry_threshold = today + timezone.timedelta(days=days)

        batches = Batch.objects.filter(
            product__seller_user_id=seller_user_id,
            is_active=True,
            expiry_date__isnull=False,
            expiry_date__lte=expiry_threshold
        ).select_related('product', 'supplier')

        if product_id:
            batches = batches.filter(product_id=product_id)
        
        if in_stock_only:
            batches = batches.filter(available_quantity__gt=0)

        batches = batches.order_by('expiry_date')

        data = []
        for batch in batches:
            urgency = "expired" if batch.is_expired else ("critical" if batch.days_until_expiry <= 7 else ("warning" if batch.days_until_expiry <= 14 else "normal"))
            
            data.append({
                "batch_id": batch.batch_id,
                "batch_name": batch.batch_name,
                "product_id": batch.product_id,
                "product_name": batch.product.product_name,
                "supplier_name": batch.supplier.supplier_name if batch.supplier else None,
                "expiry_date": batch.expiry_date,
                "days_until_expiry": batch.days_until_expiry,
                "available_quantity": batch.available_quantity,
                "selling_price": batch.selling_price,
                "urgency": urgency,
            })

        # Group by urgency for summary
        expired_count = sum(1 for b in data if b["urgency"] == "expired")
        critical_count = sum(1 for b in data if b["urgency"] == "critical")
        warning_count = sum(1 for b in data if b["urgency"] == "warning")

        return Response({
            "success": True,
            "lookup_days": days,
            "summary": {
                "expired": expired_count,
                "critical_7_days": critical_count,
                "warning_14_days": warning_count,
                "total": len(data),
            },
            "count": len(data),
            "data": data,
        }, status=status.HTTP_200_OK)


class BatchAPIView(APIView):
    """
    Full CRUD operations for Batch management.
    
    GET: Get batches with various filters
        - product_id: Filter by product
        - supplier_id: Filter by supplier  
        - batch_id: Get specific batch
        - near_expiry: Show near expiry batches first (default True)
        - include_expired: Include expired batches (default False)
        - in_stock_only: Only show batches with available quantity > 0 (default False)
    
    POST: Create a new batch
    
    PATCH: Update an existing batch
        - batch_id (required): The batch to update
    
    DELETE: Delete a batch
        - batch_id (required): The batch to delete
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Get batches with various filters. Orders by expiry date (nearest first) by default."""
        product_id = request.query_params.get("product_id")
        supplier_id = request.query_params.get("supplier_id")
        batch_id = request.query_params.get("batch_id")
        near_expiry = request.query_params.get("near_expiry", "true").lower() == "true"
        include_expired = request.query_params.get("include_expired", "false").lower() == "true"
        in_stock_only = request.query_params.get("in_stock_only", "false").lower() == "true"
        seller_user_id = request.query_params.get("seller_user") or request.user.id
        
        try:
            # If specific batch requested
            if batch_id:
                batch = Batch.objects.select_related('product', 'supplier').get(batch_id=batch_id)
                return Response(
                    {
                        "success": True,
                        "data": BatchSerializer(batch).data,
                    },
                    status=status.HTTP_200_OK,
                )
            
            # Build queryset
            batches = Batch.objects.select_related('product', 'supplier').filter(
                product__seller_user_id=seller_user_id,
                is_active=True
            )
            
            if product_id:
                batches = batches.filter(product_id=product_id)
            
            if supplier_id:
                batches = batches.filter(supplier_id=supplier_id)
            
            # Filter expired batches
            if not include_expired:
                from django.utils import timezone
                today = timezone.now().date()
                batches = batches.filter(
                    Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
                )
            
            # Filter for in-stock only
            if in_stock_only:
                batches = batches.filter(available_quantity__gt=0)
            
            # Exclude batches that have been used in Stock In operations
            # This ensures batches used in Stock In don't appear in the dropdown
            # Only exclude if product_id is provided (i.e., when fetching batches for Stock In dropdown)
            if product_id:
                # Exclude batches that have InventoryTransaction records with transaction_type="in"
                used_batch_ids = InventoryTransaction.objects.filter(
                    batch__isnull=False,
                    transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN,
                    product_id=product_id
                ).values_list('batch_id', flat=True).distinct()
                
                # Exclude used batches from the queryset
                if used_batch_ids:
                    batches = batches.exclude(batch_id__in=used_batch_ids)
            
            # Order by expiry date (nearest first) - null expiry dates go last
            if near_expiry:
                batches = batches.order_by(
                    F('expiry_date').asc(nulls_last=True),
                    '-created_at'
                )
            else:
                batches = batches.order_by('-created_at')
            
            data = BatchListSerializer(batches, many=True).data
            
            return Response(
                {
                    "success": True,
                    "count": len(data),
                    "data": data,
                },
                status=status.HTTP_200_OK,
            )
        except Batch.DoesNotExist:
            return Response(
                {"success": False, "message": "Batch not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Failed to fetch batches")
            return Response(
                {"success": False, "message": "Unable to fetch batches at the moment."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def post(self, request):
        """Create a new batch."""
        data = request.data.copy()
        
        # Validate required fields
        if not data.get('product'):
            return Response(
                {"success": False, "message": "product is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not data.get('supplier'):
            return Response(
                {"success": False, "message": "supplier is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not data.get('batch_name'):
            return Response(
                {"success": False, "message": "batch_name is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        # Check if batch with same name already exists for this product and supplier
        existing_batch = Batch.objects.filter(
            batch_name__iexact=data.get('batch_name'),
            product_id=data.get('product'),
            supplier_id=data.get('supplier')
        ).first()
        
        if existing_batch:
            return Response(
                {
                    "success": False,
                    "message": f"Batch '{existing_batch.batch_name}' already exists for this product and supplier.",
                    "batch_id": existing_batch.batch_id,
                    "data": BatchSerializer(existing_batch).data,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        serializer = BatchSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
            batch = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Batch created successfully.",
                    "batch_id": batch.batch_id,
                    "data": BatchSerializer(batch).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Batch creation failed")
            return Response(
                {"success": False, "message": "Unable to create batch at the moment."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        """Update an existing batch."""
        batch_id = request.query_params.get("batch_id")
        
        if not batch_id:
            return Response(
                {"success": False, "message": "batch_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            batch = Batch.objects.get(batch_id=batch_id)
            
            # Prevent changing product and supplier
            data = request.data.copy()
            data.pop("product", None)
            data.pop("supplier", None)
            
            serializer = BatchSerializer(batch, data=data, partial=True)
            serializer.is_valid(raise_exception=True)
            updated_batch = serializer.save()
            
            return Response(
                {
                    "success": True,
                    "message": "Batch updated successfully.",
                    "data": BatchSerializer(updated_batch).data,
                },
                status=status.HTTP_200_OK,
            )
        except Batch.DoesNotExist:
            return Response(
                {"success": False, "message": "Batch not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Batch update failed")
            return Response(
                {"success": False, "message": "Unable to update batch at the moment."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request):
        """Delete (deactivate) a batch."""
        batch_id = request.query_params.get("batch_id")
        
        if not batch_id:
            return Response(
                {"success": False, "message": "batch_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            batch = Batch.objects.get(batch_id=batch_id)
            batch_name = batch.batch_name
            
            # Soft delete - deactivate the batch
            batch.is_active = False
            batch.save(update_fields=['is_active'])
            
            return Response(
                {
                    "success": True,
                    "message": f"Batch '{batch_name}' deleted successfully.",
                },
                status=status.HTTP_200_OK,
            )
        except Batch.DoesNotExist:
            return Response(
                {"success": False, "message": "Batch not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception("Batch deletion failed")
            return Response(
                {"success": False, "message": "Unable to delete batch at the moment."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

class InventorySummaryAPIView(APIView):
    """
    GET: Get current inventory summary for all products with batch-wise details
    
    Query params:
        - product_id: Filter by specific product
        - seller_user: Filter by seller
        - batch_wise: If 'true', return batch-wise breakdown (default: false)
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Optionally filter by product or seller_user
        product_id = request.query_params.get("product_id")
        seller_user_id = request.query_params.get("seller_user")
        batch_wise = request.query_params.get("batch_wise", "false").lower() == "true"

        # Get all products (optionally filtered)
        products = Product.objects.all()
        if product_id:
            products = products.filter(product_id=product_id)
        if seller_user_id:
            products = products.filter(seller_user_id=seller_user_id)

        result = []
        for product in products:
            # Get stock in from inventory transactions
            stock_in = InventoryTransaction.objects.filter(
                product=product,
                transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN
            ).aggregate(total=Sum("quantity"))["total"] or 0

            # Get stock out from inventory transactions
            stock_out = InventoryTransaction.objects.filter(
                product=product,
                transaction_type=InventoryTransaction.TRANSACTION_TYPE_OUT
            ).aggregate(total=Sum("quantity"))["total"] or 0

            # Get quantity sold to customers from customer purchases
            sold_to_customer = CustomerPurchaseItem.objects.filter(
                product=product
            ).aggregate(total=Sum("quantity"))["total"] or 0

            # Available stock = stock_in - stock_out - sold_to_customer
            available_stock = stock_in - stock_out - sold_to_customer

            product_data = {
                "product_id": product.product_id,
                "product_name": product.product_name,
                "category": product.category,
                "brand": product.brand,
                "unit": product.unit,
                "stock_in": stock_in,
                "stock_out": stock_out,
                "sold_to_customer": sold_to_customer,
                "available_stock": available_stock,
                "minimum_stock_alert": product.minimum_stock_alert,
                "is_low_stock": available_stock <= (product.minimum_stock_alert or 0) if product.minimum_stock_alert else False,
            }
            
            # Add batch-wise breakdown if requested
            if batch_wise:
                batches = Batch.objects.filter(
                    product=product,
                    is_active=True
                ).order_by(F('expiry_date').asc(nulls_last=True))
                
                batch_data = []
                for batch in batches:
                    batch_data.append({
                        "batch_id": batch.batch_id,
                        "batch_name": batch.batch_name,
                        "supplier_name": batch.supplier.supplier_name if batch.supplier else None,
                        "expiry_date": batch.expiry_date,
                        "available_quantity": batch.available_quantity,
                        "initial_quantity": batch.initial_quantity,
                        "selling_price": batch.selling_price,
                        "is_expired": batch.is_expired,
                        "days_until_expiry": batch.days_until_expiry,
                    })
                product_data["batches"] = batch_data
                product_data["batch_count"] = len(batch_data)
            
            result.append(product_data)

        return Response({
            "success": True,
            "count": len(result),
            "data": result,
        }, status=status.HTTP_200_OK)

class InventoryStockInAPIView(APIView):
    """
    POST: Add stock in transaction (add to inventory)
    
    If batch_id is provided, updates the batch's available_quantity.
    If batch_name is provided without batch_id, creates a new batch or updates existing.
    Also updates the product's minimum_stock_alert field.
    
    Now accepts expiry_date, manufacturing_date, and category fields.
    If category is provided, updates the product's category.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data.copy()
        data["transaction_type"] = InventoryTransaction.TRANSACTION_TYPE_IN
        
        batch_id = data.get("batch")
        batch_name = data.get("batch_name", "")
        product_id = data.get("product")
        quantity = int(data.get("quantity", 0))
        category = data.get("category")
        expiry_date = data.get("expiry_date")
        manufacturing_date = data.get("manufacturing_date")
        
        batch = None
        batch_updated = False
        
        # Handle batch - either by batch_id or batch_name
        if batch_id:
            # Handle batch by batch_id
            try:
                batch = Batch.objects.get(batch_id=batch_id)
                # Set batch_id in data so transaction links to batch
                data["batch"] = batch.batch_id
                data["batch_name"] = batch.batch_name
                
                # Update batch expiry_date if provided
                # Note: Do NOT update available_quantity for Stock In operations
                if expiry_date:
                    batch.expiry_date = expiry_date
                
                # Update batch manufacturing_date if provided
                if manufacturing_date:
                    batch.manufacturing_date = manufacturing_date
                
                # Save batch with updated dates only (not available_quantity)
                update_fields = []
                if expiry_date:
                    update_fields.append('expiry_date')
                if manufacturing_date:
                    update_fields.append('manufacturing_date')
                
                # Only save if there are fields to update
                if update_fields:
                    batch.save(update_fields=update_fields)
                
                batch_updated = True
            except Batch.DoesNotExist:
                pass
        elif batch_name and batch_name.strip() and product_id:
            # Handle batch by batch_name - find existing batch
            try:
                # Try to find existing batch by name and product
                batch = Batch.objects.get(
                    batch_name=batch_name.strip(),
                    product_id=product_id
                )
                # Set batch_id in data so transaction links to batch
                data["batch"] = batch.batch_id
                
                # Update batch expiry_date if provided
                # Note: Do NOT update available_quantity for Stock In operations
                if expiry_date:
                    batch.expiry_date = expiry_date
                
                # Update batch manufacturing_date if provided
                if manufacturing_date:
                    batch.manufacturing_date = manufacturing_date
                
                # Save batch with updated dates only (not available_quantity)
                update_fields = []
                if expiry_date:
                    update_fields.append('expiry_date')
                if manufacturing_date:
                    update_fields.append('manufacturing_date')
                
                # Only save if there are fields to update
                if update_fields:
                    batch.save(update_fields=update_fields)
                
                batch_updated = True
            except Batch.DoesNotExist:
                # Batch not found by name - cannot create without supplier
                # batch_name will be stored in transaction but batch won't be created
                pass
        
        serializer = InventoryTransactionSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
            transaction = serializer.save()
            
            # After transaction is saved, ensure batch dates are updated if transaction is linked to a batch
            # This ensures dates are always updated even if batch wasn't found before save
            if transaction.batch and (expiry_date or manufacturing_date):
                # Use the batch from transaction if we don't have one yet
                if not batch:
                    batch = transaction.batch
                
                # Refresh batch from database to get latest state
                batch.refresh_from_db()
                needs_update = False
                
                # Update batch expiry_date if provided and different
                if expiry_date and batch.expiry_date != expiry_date:
                    batch.expiry_date = expiry_date
                    needs_update = True
                
                # Update batch manufacturing_date if provided and different
                if manufacturing_date and batch.manufacturing_date != manufacturing_date:
                    batch.manufacturing_date = manufacturing_date
                    needs_update = True
                
                # Save batch with updated dates if any changes are needed
                if needs_update:
                    update_fields = []
                    if expiry_date:
                        update_fields.append('expiry_date')
                    if manufacturing_date:
                        update_fields.append('manufacturing_date')
                    batch.save(update_fields=update_fields)
                    batch_updated = True
            
            # Update product's minimum_stock_alert by adding the stock in quantity
            product = transaction.product
            current_alert = product.minimum_stock_alert or 0
            product.minimum_stock_alert = current_alert + transaction.quantity
            
            # Update product category if provided
            if category:
                product.category = category
                product.save(update_fields=['minimum_stock_alert', 'category'])
            else:
                product.save(update_fields=['minimum_stock_alert'])
            
            response_data = {
                "success": True,
                "message": "Stock in recorded successfully.",
                "transaction_id": transaction.transaction_id,
                "minimum_stock_alert": product.minimum_stock_alert,
                "data": InventoryTransactionSerializer(transaction).data,
            }
            
            if category:
                response_data["category_updated"] = category
            
            # Refresh batch from database to get latest dates
            if batch:
                batch.refresh_from_db()
                response_data["batch_updated"] = {
                    "batch_id": batch.batch_id,
                    "batch_name": batch.batch_name,
                    "available_quantity": batch.available_quantity,  # Current quantity (not updated during Stock In)
                    "expiry_date": str(batch.expiry_date) if batch.expiry_date else None,
                    "manufacturing_date": str(batch.manufacturing_date) if batch.manufacturing_date else None,
                }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
        except serializers.ValidationError as exc:
            return Response({"success": False, "errors": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Stock in failed")
            return Response({"success": False, "message": "Unable to record stock in."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class InventoryStockOutAPIView(APIView):
    """
    POST: Add stock out transaction (remove from inventory)
    
    If batch_id is provided, deducts from the batch's available_quantity.
    Validates that batch has sufficient quantity before allowing stock out.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data.copy()
        data["transaction_type"] = InventoryTransaction.TRANSACTION_TYPE_OUT
        
        batch_id = data.get("batch")
        quantity = int(data.get("quantity", 0))
        
        batch = None
        batch_updated = False
        
        # Handle batch
        if batch_id:
            try:
                batch = Batch.objects.get(batch_id=batch_id)
                # Validate sufficient quantity
                if batch.available_quantity < quantity:
                    return Response({
                        "success": False,
                        "message": f"Insufficient batch quantity. Available: {batch.available_quantity}, Requested: {quantity}",
                    }, status=status.HTTP_400_BAD_REQUEST)
                # Deduct from batch available quantity
                batch.available_quantity = batch.available_quantity - quantity
                batch.save(update_fields=['available_quantity'])
                batch_updated = True
                data["batch_name"] = batch.batch_name
            except Batch.DoesNotExist:
                pass
        
        serializer = InventoryTransactionSerializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
            transaction = serializer.save()
            
            response_data = {
                "success": True,
                "message": "Stock out recorded successfully.",
                "transaction_id": transaction.transaction_id,
                "data": InventoryTransactionSerializer(transaction).data,
            }
            
            if batch and batch_updated:
                response_data["batch_updated"] = {
                    "batch_id": batch.batch_id,
                    "batch_name": batch.batch_name,
                    "new_available_quantity": batch.available_quantity,
                }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
        except serializers.ValidationError as exc:
            return Response({"success": False, "errors": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Stock out failed")
            return Response({"success": False, "message": "Unable to record stock out."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# customer flow

class SellerProductsAPIView(APIView):
    
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            seller_user = request.user
            
            # Verify user is a seller
            if seller_user.role.role_id != UserRole.ROLE_SELLER:
                return Response(
                    {"success": False, "error": "Only sellers can access this endpoint."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Get all products for this seller
            products = Product.objects.filter(seller_user=seller_user).order_by('-created_at')
            serializer = ProductListSerializer(products, many=True)

            return Response({
                "success": True,
                "count": len(serializer.data),
                "data": serializer.data,
            }, status=status.HTTP_200_OK)

        except Exception as exc:
            logger.error(f"Error fetching seller products: {exc}")
            return Response(
                {"success": False, "error": "Failed to fetch products."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SellerCustomersAPIView(APIView):
    
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            seller_user = request.user
            
            # Verify user is a seller
            if seller_user.role.role_id != UserRole.ROLE_SELLER:
                return Response(
                    {"success": False, "error": "Only sellers can access this endpoint."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            customers = Customer.objects.filter(seller_user=seller_user).order_by('full_name')
            serializer = CustomerSerializer(customers, many=True)

            return Response({
                "success": True,
                "count": len(serializer.data),
                "data": serializer.data,
            }, status=status.HTTP_200_OK)

        except Exception as exc:
            logger.error(f"Error fetching seller customers: {exc}")
            return Response(
                {"success": False, "error": "Failed to fetch customers."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def post(self, request):
        """Add a new customer."""
        try:
            seller_user = request.user
            
            # Verify user is a seller
            if seller_user.role.role_id != UserRole.ROLE_SELLER:
                return Response(
                    {"success": False, "error": "Only sellers can create customers."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Add seller_user to request data - pass the User object, not just the ID
            # The serializer will handle the validation
            request_data = request.data.copy()
            request_data['seller_user'] = seller_user.id

            serializer = CustomerSerializer(data=request_data)
            if serializer.is_valid():
                # Save with seller_user object to ensure proper validation
                serializer.save(seller_user=seller_user)
                return Response({
                    "success": True,
                    "message": "Customer created successfully.",
                    "data": serializer.data,
                }, status=status.HTTP_201_CREATED)
            else:
                return Response(
                    {"success": False, "errors": serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as exc:
            logger.error(f"Error creating customer: {exc}")
            import traceback
            logger.error(traceback.format_exc())
            return Response(
                {"success": False, "error": f"Failed to create customer: {str(exc)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        """
        Update an existing customer (partial update).
        
        Query params:
        - customer_id (required): The ID of the customer to update
        
        Body: Fields to update (full_name, email, mobile_number, whatsapp_number, address, gst_number)
        """
        customer_id = request.query_params.get("customer_id")
        
        if not customer_id:
            return Response(
                {"success": False, "message": "customer_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            # Get the customer and verify ownership
            customer = Customer.objects.get(
                customer_id=customer_id,
                seller_user=request.user
            )
            
            # Prevent changing seller_user
            data = request.data.copy()
            data.pop("seller_user", None)
            
            serializer = CustomerSerializer(customer, data=data, partial=True)
            serializer.is_valid(raise_exception=True)
            updated_customer = serializer.save()
            
            return Response(
                {
                    "success": True,
                    "message": "Customer updated successfully.",
                    "data": CustomerSerializer(updated_customer).data,
                },
                status=status.HTTP_200_OK,
            )
        except Customer.DoesNotExist:
            return Response(
                {"success": False, "message": "Customer not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except serializers.ValidationError as exc:
            return Response(
                {"success": False, "errors": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception("Customer update failed")
            return Response(
                {
                    "success": False,
                    "message": "Unable to update customer at the moment.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CustomerCartAPIView(APIView):
    """
    GET: Get cart items for a customer
    POST: Add product to cart (with optional batch selection)
    PATCH: Update cart item quantity or batch
    DELETE: Remove item from cart
    
    Supports batch-wise cart management. If batch is specified, the item will be
    tracked with that specific batch. Batches are prioritized by nearest expiry date.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Get all cart items for a customer."""
        try:
            customer_id = request.query_params.get('customer_id')
            
            if not customer_id:
                return Response(
                    {"success": False, "error": "customer_id is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            cart_items = CustomerCart.objects.filter(customer_id=customer_id).select_related('customer', 'product', 'batch')
            serializer = CustomerCartSerializer(cart_items, many=True)

            return Response({
                "success": True,
                "count": len(serializer.data),
                "data": serializer.data,
            }, status=status.HTTP_200_OK)

        except Exception as exc:
            logger.error(f"Error fetching cart items: {exc}")
            return Response(
                {"success": False, "error": "Failed to fetch cart items."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def post(self, request):
        """Add a product to cart with optional batch selection."""
        try:
            seller_user = request.user
            
            # Verify user is a seller
            if seller_user.role.role_id != UserRole.ROLE_SELLER:
                return Response(
                    {"success": False, "error": "Only sellers can access this endpoint."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Validate required fields
            customer_id = request.data.get('customer')
            product_id = request.data.get('product')
            quantity = request.data.get('quantity')
            batch_id = request.data.get('batch')  # Optional batch selection
            auto_select_batch = request.data.get('auto_select_batch', True)  # Auto-select nearest expiry batch

            if not customer_id:
                return Response(
                    {"success": False, "error": "customer is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not product_id:
                return Response(
                    {"success": False, "error": "product is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not quantity or int(quantity) <= 0:
                return Response(
                    {"success": False, "error": "quantity must be greater than 0."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Verify customer belongs to seller
            try:
                customer = Customer.objects.get(customer_id=customer_id, seller_user=seller_user)
            except Customer.DoesNotExist:
                return Response(
                    {"success": False, "error": "Customer not found or does not belong to you."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Verify product belongs to seller
            try:
                product = Product.objects.get(product_id=product_id, seller_user=seller_user)
            except Product.DoesNotExist:
                return Response(
                    {"success": False, "error": "Product not found or does not belong to you."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Handle batch selection
            batch = None
            if batch_id:
                try:
                    batch = Batch.objects.get(batch_id=batch_id, product=product)
                    if batch.available_quantity < int(quantity):
                        return Response(
                            {"success": False, "error": f"Insufficient batch quantity. Available: {batch.available_quantity}"},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                except Batch.DoesNotExist:
                    return Response(
                        {"success": False, "error": "Batch not found or does not belong to this product."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
            elif auto_select_batch:
                # Auto-select batch with nearest expiry date that has sufficient quantity
                from django.utils import timezone
                today = timezone.now().date()
                batch = Batch.objects.filter(
                    product=product,
                    is_active=True,
                    available_quantity__gte=int(quantity)
                ).filter(
                    Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
                ).order_by(
                    F('expiry_date').asc(nulls_last=True)
                ).first()

            # Check if product (with same batch) already exists in cart
            cart_lookup = {'customer': customer, 'product': product}
            if batch:
                cart_lookup['batch'] = batch
            else:
                cart_lookup['batch__isnull'] = True
            
            try:
                cart_item = CustomerCart.objects.get(**cart_lookup)
                # Update existing cart item
                cart_item.quantity = int(quantity)
                cart_item.save()
                created = False
            except CustomerCart.DoesNotExist:
                # Create new cart item
                cart_item = CustomerCart.objects.create(
                    customer=customer,
                    product=product,
                    batch=batch,
                    quantity=int(quantity)
                )
                created = True

            serializer = CustomerCartSerializer(cart_item)
            response_data = {
                "success": True,
                "message": "Item added to cart." if created else "Cart item updated.",
                "data": serializer.data,
            }
            
            if batch:
                response_data["batch_selected"] = {
                    "batch_id": batch.batch_id,
                    "batch_name": batch.batch_name,
                    "expiry_date": batch.expiry_date,
                    "available_quantity": batch.available_quantity,
                }
            
            return Response(response_data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

        except Exception as exc:
            logger.error(f"Error adding to cart: {exc}")
            import traceback
            logger.error(traceback.format_exc())
            return Response(
                {"success": False, "error": f"Failed to add item to cart: {str(exc)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def patch(self, request):
        """Update cart item quantity or batch."""
        try:
            cart_id = request.data.get('cart_id')
            quantity = request.data.get('quantity')
            batch_id = request.data.get('batch')

            if not cart_id:
                return Response(
                    {"success": False, "error": "cart_id is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            cart_item = CustomerCart.objects.get(cart_id=cart_id)
            
            if quantity is not None:
                cart_item.quantity = int(quantity)
            
            if batch_id is not None:
                if batch_id:
                    try:
                        batch = Batch.objects.get(batch_id=batch_id, product=cart_item.product)
                        cart_item.batch = batch
                    except Batch.DoesNotExist:
                        return Response(
                            {"success": False, "error": "Batch not found."},
                            status=status.HTTP_404_NOT_FOUND,
                        )
                else:
                    cart_item.batch = None
            
            cart_item.save()

            serializer = CustomerCartSerializer(cart_item)
            return Response({
                "success": True,
                "message": "Cart item updated.",
                "data": serializer.data,
            }, status=status.HTTP_200_OK)

        except CustomerCart.DoesNotExist:
            return Response(
                {"success": False, "error": "Cart item not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error(f"Error updating cart item: {exc}")
            return Response(
                {"success": False, "error": "Failed to update cart item."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request):
        """Remove item from cart."""
        try:
            cart_id = request.data.get('cart_id')

            if not cart_id:
                return Response(
                    {"success": False, "error": "cart_id is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            cart_item = CustomerCart.objects.get(cart_id=cart_id)
            cart_item.delete()

            return Response({
                "success": True,
                "message": "Item removed from cart.",
            }, status=status.HTTP_200_OK)

        except CustomerCart.DoesNotExist:
            return Response(
                {"success": False, "error": "Cart item not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error(f"Error removing from cart: {exc}")
            return Response(
                {"success": False, "error": "Failed to remove item from cart."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CustomerPurchaseAPIView(APIView):
    """
    POST: Place an order (create purchase from cart items)
    GET: Get purchase history for a customer
    
    Handles batch-wise sales. When an order is placed:
    - Deducts quantity from batch's available_quantity
    - Records batch information in purchase items
    - Prioritizes near-expiry batches for FIFO stock management
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Place an order from cart items with batch-wise stock deduction."""
        try:
            customer_id = request.data.get('customer_id')
            
            if not customer_id:
                return Response(
                    {"success": False, "error": "customer_id is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            customer = Customer.objects.get(customer_id=customer_id)
            cart_items = CustomerCart.objects.filter(customer_id=customer_id).select_related('product', 'batch')

            if not cart_items.exists():
                return Response(
                    {"success": False, "error": "Cart is empty."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Validate batch quantities before processing
            insufficient_stock = []
            for cart_item in cart_items:
                if cart_item.batch:
                    if cart_item.batch.available_quantity < cart_item.quantity:
                        insufficient_stock.append({
                            "product": cart_item.product.product_name,
                            "batch": cart_item.batch.batch_name,
                            "available": cart_item.batch.available_quantity,
                            "requested": cart_item.quantity,
                        })
            
            if insufficient_stock:
                return Response(
                    {
                        "success": False,
                        "error": "Insufficient batch quantities.",
                        "insufficient_items": insufficient_stock,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Generate invoice number
            invoice_number = f"INV-{uuid.uuid4().hex[:8].upper()}"

            # Create purchase record
            purchase = CustomerPurchase.objects.create(
                customer=customer,
                invoice_number=invoice_number,
            )

            # Create purchase items and calculate total
            from decimal import Decimal
            total_amount = Decimal('0')
            batch_updates = []
            
            for cart_item in cart_items:
                product = cart_item.product
                batch = cart_item.batch
                quantity = cart_item.quantity
                
                # Use batch price if available, otherwise use product price
                if batch and batch.selling_price:
                    unit_price = Decimal(str(batch.selling_price))
                else:
                    unit_price = Decimal(str(product.mrp or product.sale_price or 0))
                
                gst_value = Decimal(str(product.gst or 0))

                # Calculate line total: quantity * unit_price * (1 + gst/100)
                line_total = Decimal(str(quantity)) * unit_price * (Decimal('1') + gst_value / Decimal('100'))

                # Create purchase item with batch reference
                CustomerPurchaseItem.objects.create(
                    customer_purchase=purchase,
                    product=product,
                    batch=batch,
                    quantity=quantity,
                    unit_price=unit_price,
                    gst=gst_value,
                    line_total=line_total,
                )

                # Deduct from batch quantity if batch is specified
                if batch:
                    batch.available_quantity = max(0, batch.available_quantity - quantity)
                    batch.save(update_fields=['available_quantity'])
                    batch_updates.append({
                        "batch_id": batch.batch_id,
                        "batch_name": batch.batch_name,
                        "quantity_deducted": quantity,
                        "new_available_quantity": batch.available_quantity,
                    })

                total_amount += line_total

            # Update purchase total
            purchase.total_amount = total_amount
            purchase.save()

            # Clear cart
            cart_items.delete()

            serializer = CustomerPurchaseSerializer(purchase)
            response_data = {
                "success": True,
                "message": "Purchase created successfully.",
                "data": serializer.data,
            }
            
            if batch_updates:
                response_data["batch_updates"] = batch_updates
            
            return Response(response_data, status=status.HTTP_201_CREATED)

        except Customer.DoesNotExist:
            return Response(
                {"success": False, "error": "Customer not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error(f"Error creating purchase: {exc}")
            return Response(
                {"success": False, "error": "Failed to create purchase."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def get(self, request):
        """Get purchase history for a customer or all customers."""
        try:
            seller_user = request.user
            customer_id = request.query_params.get('customer_id')
            
            # Build queryset - filter by seller's customers
            if customer_id:
                # Filter by specific customer (must belong to seller)
                purchases = CustomerPurchase.objects.filter(
                    customer_id=customer_id,
                    customer__seller_user=seller_user
                ).prefetch_related('items__product').order_by('-invoice_date')
            else:
                # Return all purchases for seller's customers
                purchases = CustomerPurchase.objects.filter(
                    customer__seller_user=seller_user
                ).prefetch_related('items__product').order_by('-invoice_date')

            serializer = CustomerPurchaseSerializer(purchases, many=True)
            return Response({
                "success": True,
                "count": len(serializer.data),
                "data": serializer.data,
            }, status=status.HTTP_200_OK)

        except Exception as exc:
            logger.error(f"Error fetching purchase history: {exc}")
            return Response(
                {"success": False, "error": "Failed to fetch purchase history."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CustomerInvoiceDetailAPIView(APIView):
    """
    GET: Get invoice details by purchase_id or invoice_number
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Fetch invoice details."""
        try:
            purchase_id = request.query_params.get('purchase_id')
            invoice_number = request.query_params.get('invoice_number')

            if not purchase_id and not invoice_number:
                return Response(
                    {"success": False, "error": "purchase_id or invoice_number is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if purchase_id:
                purchase = CustomerPurchase.objects.prefetch_related('items__product').get(purchase_id=purchase_id)
            else:
                purchase = CustomerPurchase.objects.prefetch_related('items__product').get(invoice_number=invoice_number)

            serializer = CustomerPurchaseSerializer(purchase)
            return Response({
                "success": True,
                "data": serializer.data,
            }, status=status.HTTP_200_OK)

        except CustomerPurchase.DoesNotExist:
            return Response(
                {"success": False, "error": "Invoice not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error(f"Error fetching invoice: {exc}")
            return Response(
                {"success": False, "error": "Failed to fetch invoice."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CustomerPaymentAPIView(APIView):
    """
    POST: add payment record (seller only)
    GET: get all invoices/purchases with payment status by customer_id (authenticated users)
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSeller()]
        return [IsAuthenticated()]

    def post(self, request):
        """Add a new payment record (seller only)."""
        serializer = CustomerPaymentSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            payment = serializer.save()
            return Response(
                {
                    "success": True,
                    "message": "Payment record added successfully.",
                    "payment_id": payment.payment_id,
                    "data": CustomerPaymentSerializer(payment).data,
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
        Get all purchases with payment status for a specific customer, or all customers if customer_id is not provided.
        """
        customer_id = request.query_params.get("customer_id")

        # Check if the customer_payment table has the required column
        from django.db import connection
        try:
            with connection.cursor() as cursor:
                cursor.execute("SHOW COLUMNS FROM customer_payment LIKE 'customer_purchase_id'")
                has_column = cursor.fetchone() is not None
            if not has_column:
                return Response(
                    {
                        "success": False,
                        "message": "Database schema is missing required column. Please run: python manage.py migrate",
                        "error": "The customer_payment table is missing the customer_purchase_id column. Run migrations to fix this.",
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
        except Exception as schema_check_error:
            # If we can't check the schema, continue and let the actual query fail with a better error
            logger.warning(f"Could not check database schema: {schema_check_error}")

        try:
            if customer_id:
                # Verify customer exists
                customer = Customer.objects.get(customer_id=customer_id)
                # Fetch all purchases for this customer (with items for amount calculation)
                purchases = (
                    CustomerPurchase.objects.select_related("customer")
                    .prefetch_related("items")
                    .filter(customer_id=customer_id)
                    .order_by("-invoice_date", "-created_at")
                )
                # Build response with payment status and per-invoice totals
                data = []
                for purchase in purchases:
                    # Sum all payments done for this purchase
                    # Try using reverse relation, fallback to 0 if column doesn't exist
                    try:
                        payment_agg = purchase.payments.aggregate(total_paid=Sum("amount"))
                        total_paid = float(payment_agg["total_paid"] or 0)
                    except Exception as e:
                        # If the customer_purchase_id column doesn't exist, assume no payments
                        logger.warning(f"Could not fetch payments for purchase {purchase.purchase_id}: {e}")
                        total_paid = 0.0
                    # Get total amount from purchase
                    total_amount = float(purchase.total_amount or 0)

                    # Calculate outstanding amount and payment status
                    outstanding = max(total_amount - total_paid, 0)
                    if total_amount <= 0:
                        payment_status = "pending"
                    elif outstanding <= 0:
                        payment_status = "received"
                    else:
                        payment_status = "partial"
                    purchase_data = {
                        "customer_purchase_id": purchase.purchase_id,
                        "customer_id": purchase.customer.customer_id,
                        "customer_name": purchase.customer.full_name,
                        "invoice_number": purchase.invoice_number,
                        "invoice_date": purchase.invoice_date,
                        "total_amount": round(total_amount, 2),
                        "paid_amount": round(total_paid, 2),
                        "outstanding_amount": round(outstanding, 2),
                        "payment_status": payment_status,
                    }
                    data.append(purchase_data)
                return Response(
                    {
                        "success": True,
                        "customer_id": customer_id,
                        "customer_name": customer.full_name,
                        "count": len(data),
                        "data": data,
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                # Fetch all purchases for all customers (with items for amount calculation)
                purchases = (
                    CustomerPurchase.objects.select_related("customer")
                    .prefetch_related("items")
                    .all()
                    .order_by("-invoice_date", "-created_at")
                )
                data = []
                for purchase in purchases:
                    # Try using reverse relation, fallback to 0 if column doesn't exist
                    try:
                        payment_agg = purchase.payments.aggregate(total_paid=Sum("amount"))
                        total_paid = float(payment_agg["total_paid"] or 0)
                    except Exception as e:
                        # If the customer_purchase_id column doesn't exist, assume no payments
                        logger.warning(f"Could not fetch payments for purchase {purchase.purchase_id}: {e}")
                        total_paid = 0.0
                    total_amount = float(purchase.total_amount or 0)

                    outstanding = max(total_amount - total_paid, 0)
                    if total_amount <= 0:
                        payment_status = "pending"
                    elif outstanding <= 0:
                        payment_status = "received"
                    else:
                        payment_status = "partial"
                    purchase_data = {
                        "customer_purchase_id": purchase.purchase_id,
                        "customer_id": purchase.customer.customer_id,
                        "customer_name": purchase.customer.full_name,
                        "invoice_number": purchase.invoice_number,
                        "invoice_date": purchase.invoice_date,
                        "total_amount": round(total_amount, 2),
                        "paid_amount": round(total_paid, 2),
                        "outstanding_amount": round(outstanding, 2),
                        "payment_status": payment_status,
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
        except Customer.DoesNotExist:
            return Response(
                {"success": False, "message": "Customer not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.exception("Failed to fetch customer payment data")
            error_msg = str(exc)
            # Check if it's a missing column error
            if "Unknown column" in error_msg and "customer_purchase_id" in error_msg:
                return Response(
                    {
                        "success": False,
                        "message": "Database schema mismatch. Please run migrations: python manage.py migrate",
                        "error": "The customer_payment table is missing the customer_purchase_id column.",
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            return Response(
                {
                    "success": False,
                    "message": f"Unable to fetch payment data at the moment. Error: {error_msg}",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CustomerOutstandingAPIView(APIView):
    """
    GET: Show outstanding for customers (can filter by customer_id)
    Response: customer_id, customer_name, total_amount, paid_amount, outstanding
    Only shows customers belonging to the logged-in seller.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        customer_id = request.query_params.get("customer_id")

        # Build customer queryset - filter by logged-in seller
        customers = Customer.objects.filter(seller_user=request.user)
        if customer_id:
            customers = customers.filter(customer_id=customer_id)

        result = []
        for customer in customers:
            # Get all purchases for this customer
            purchases = CustomerPurchase.objects.filter(customer=customer)
            
            # Sum total amount from all purchase items (including GST)
            # Use line_total which is already calculated as: quantity * unit_price * (1 + gst/100)
            total_amount = 0
            for purchase in purchases:
                items = purchase.items.all()
                for item in items:
                    # line_total is already calculated and includes GST
                    line_total = float(item.line_total or 0)
                    total_amount += line_total

            # Sum paid amount from all payments for this customer
            paid_amount = CustomerPayment.objects.filter(
                customer_purchase__customer=customer
            ).aggregate(total_paid=Sum('amount'))['total_paid'] or 0

            outstanding = max(total_amount - float(paid_amount), 0)

            result.append({
                "customer_id": customer.customer_id,
                "customer_name": customer.full_name,
                "total_amount": round(total_amount, 2),
                "paid_amount": round(float(paid_amount), 2),
                "outstanding": round(outstanding, 2),
            })

        return Response({
            "success": True,
            "count": len(result),
            "data": result,
        }, status=status.HTTP_200_OK)
