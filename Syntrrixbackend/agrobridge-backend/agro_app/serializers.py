from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Sum
from rest_framework import serializers

from .models import (
    User, UserMeta, UserRole, Supplier, Product, Batch, ProductPurchase, ProductPurchaseItem, SupplierPayment, InventoryTransaction,
    Customer, CustomerCart, CustomerPurchase, CustomerPurchaseItem, CustomerPayment, Category, Bot
)

# InventoryTransaction serializer for stock in/out
class InventoryTransactionSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    batch_name = serializers.CharField(required=False, allow_blank=True)
    batch_info = serializers.SerializerMethodField()

    class Meta:
        model = InventoryTransaction
        fields = [
            "transaction_id",
            "product",
            "product_name",
            "batch",
            "batch_name",
            "batch_info",
            "quantity",
            "transaction_type",
            "reason",
            "reference_id",
            "date",
            "expiry_date",
            "manufacturing_date",
            "created_at",
        ]
        extra_kwargs = {
            "transaction_id": {"read_only": True},
            "created_at": {"read_only": True},
            "product_name": {"read_only": True},
            "batch_info": {"read_only": True},
            "batch": {"required": False, "allow_null": True},
            "expiry_date": {"required": False, "allow_null": True},
            "manufacturing_date": {"required": False, "allow_null": True},
        }

    def get_batch_info(self, obj):
        if obj.batch:
            return {
                "batch_id": obj.batch.batch_id,
                "batch_name": obj.batch.batch_name,
                "expiry_date": obj.batch.expiry_date,
                "available_quantity": obj.batch.available_quantity,
                "purchase_price": str(obj.batch.purchase_price) if obj.batch.purchase_price else None,
                "selling_price": str(obj.batch.selling_price) if obj.batch.selling_price else None,
                "mrp": str(obj.batch.mrp) if obj.batch.mrp else None,
            }
        return None

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value

    def validate(self, attrs):
        # Ensure transaction_type is valid
        if attrs.get('transaction_type') not in [InventoryTransaction.TRANSACTION_TYPE_IN, InventoryTransaction.TRANSACTION_TYPE_OUT]:
            raise serializers.ValidationError("Invalid transaction type.")
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    default_error_messages = {
        "invalid_credentials": "Invalid email or password.",
        "inactive": "User account is inactive.",
    }

    def validate(self, attrs):
        email = attrs.get("email")
        password = attrs.get("password")

        try:
            user = User.objects.select_related("role", "meta").get(email=email)
        except User.DoesNotExist as exc:
            raise serializers.ValidationError(
                self.error_messages["invalid_credentials"],
                code="invalid_credentials",
            ) from exc

        if not check_password(password, user.password):
            raise serializers.ValidationError(
                self.error_messages["invalid_credentials"],
                code="invalid_credentials",
            )

        if user.status != User.STATUS_ACTIVE:
            raise serializers.ValidationError(
                self.error_messages["inactive"],
                code="inactive",
            )

        attrs["user"] = user
        return attrs


class BaseRegistrationSerializer(serializers.ModelSerializer):
    role_id = None

    class Meta:
        model = User
        fields = [
            "full_name",
            "password",
            "email",
            "phone",
            "company_name",
            "gst_number",
            "address",
            "status",
        ]
        extra_kwargs = {
            "password": {"write_only": True},
            "status": {"required": False},
            "company_name": {"required": False, "allow_blank": True},
            "gst_number": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
        }

    def create(self, validated_data):
        validated_data["password"] = make_password(validated_data["password"])
        if not self.role_id:
            raise serializers.ValidationError("Role is not configured.")
        try:
            role = UserRole.objects.get(role_id=self.role_id)
        except UserRole.DoesNotExist as exc:
            raise serializers.ValidationError("Role not found.") from exc
        status_value = validated_data.get("status") or User.STATUS_PENDING
        validated_data["status"] = status_value
        return User.objects.create(role=role, **validated_data)


class BuyerRegistrationSerializer(BaseRegistrationSerializer):
    role_id = UserRole.ROLE_BUYER


class SellerRegistrationSerializer(BaseRegistrationSerializer):
    role_id = UserRole.ROLE_SELLER

    pan_number = serializers.CharField(max_length=10)
    account_holder_name = serializers.CharField(max_length=150)
    account_number = serializers.CharField(max_length=30)
    ifsc_code = serializers.CharField(max_length=11)
    bank_name = serializers.CharField(max_length=120)

    class Meta(BaseRegistrationSerializer.Meta):
        fields = BaseRegistrationSerializer.Meta.fields + [
            "pan_number",
            "account_holder_name",
            "account_number",
            "ifsc_code",
            "bank_name",
        ]

    def create(self, validated_data):
        meta_fields = {
            "pan_number": validated_data.pop("pan_number"),
            "account_holder_name": validated_data.pop("account_holder_name"),
            "account_number": validated_data.pop("account_number"),
            "ifsc_code": validated_data.pop("ifsc_code"),
            "bank_name": validated_data.pop("bank_name"),
        }
        user = super().create(validated_data)
        UserMeta.objects.create(user=user, **meta_fields)
        return user


class UserDetailSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    meta = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "company_name",
            "gst_number",
            "address",
            "status",
            "role",
            "meta",
            "created_at",
            "updated_at",
        ]

    def get_role(self, obj):
        return {
            "id": obj.role.role_id,
            "name": obj.role.name,
        }

    def get_meta(self, obj):
        if not hasattr(obj, "meta") or obj.meta is None:
            return None
        return {
            "pan_number": obj.meta.pan_number,
            "account_holder_name": obj.meta.account_holder_name,
            "account_number": obj.meta.account_number,
            "ifsc_code": obj.meta.ifsc_code,
            "bank_name": obj.meta.bank_name,
        }


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = [
            "supplier_id",
            "supplier_name",
            "email_id",
            "seller_user",
            "mobile_number",
            "whatsapp_number",
            "business_name",
            "address",
            "gst_number",
            "payment_type",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "supplier_id": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "whatsapp_number": {"required": False, "allow_blank": True},
            "business_name": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
            "gst_number": {"required": False, "allow_blank": True},
        }


class BotSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bot
        fields = [
            "bot_id",
            "seller_user",
            "name",
            "flow",
            "design",
            "is_published",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "bot_id": {"read_only": True},
            "seller_user": {"read_only": True},
            "is_published": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
        }

    def validate_seller_user(self, value):
        """Validate that the seller_user is actually a seller."""
        if value.role.role_id != UserRole.ROLE_SELLER:
            raise serializers.ValidationError(
                "The provided user must have a seller role."
            )
        return value


class ProductSerializer(serializers.ModelSerializer):
    seller_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role__role_id=UserRole.ROLE_SELLER),
        required=True
    )

    class Meta:
        model = Product
        fields = [
            "product_id",
            "product_name",
            "seller_user",
            "category",
            "brand",
            "unit",
            "purchase_price",
            "sale_price",
            "mrp",
            "gst",
            "minimum_stock_alert",
            "barcode",
            "description",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "product_id": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "barcode": {"required": False},
            "seller_user": {"required": True},
        }

    def validate_seller_user(self, value):
        if value.role.role_id != UserRole.ROLE_SELLER:
            raise serializers.ValidationError("The provided user must have a seller role.")
        return value

    def create(self, validated_data):
        # Auto-generate barcode if not provided
        if not validated_data.get("barcode"):
            import uuid
            validated_data["barcode"] = str(uuid.uuid4())
        return super().create(validated_data)


class BatchSerializer(serializers.ModelSerializer):
    """
    Serializer for Batch model with comprehensive batch information.
    """
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    days_until_expiry = serializers.IntegerField(read_only=True)
    stock_status = serializers.SerializerMethodField()

    class Meta:
        model = Batch
        fields = [
            "batch_id",
            "batch_name",
            "product",
            "product_name",
            "supplier",
            "supplier_name",
            "expiry_date",
            "manufacturing_date",
            "purchase_price",
            "selling_price",
            "mrp",
            "initial_quantity",
            "available_quantity",
            "is_active",
            "is_expired",
            "days_until_expiry",
            "stock_status",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "batch_id": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "product_name": {"read_only": True},
            "supplier_name": {"read_only": True},
            "is_expired": {"read_only": True},
            "days_until_expiry": {"read_only": True},
            "available_quantity": {"required": False},
        }

    def get_stock_status(self, obj):
        """Calculate stock status for the batch."""
        if obj.available_quantity <= 0:
            return "out_of_stock"
        elif obj.available_quantity < 10:
            return "low_stock"
        return "in_stock"

    def validate(self, attrs):
        """Validate batch data."""
        expiry_date = attrs.get('expiry_date')
        manufacturing_date = attrs.get('manufacturing_date')
        
        if expiry_date and manufacturing_date:
            if expiry_date <= manufacturing_date:
                raise serializers.ValidationError({
                    "expiry_date": "Expiry date must be after manufacturing date."
                })
        
        return attrs

    def create(self, validated_data):
        """Create batch with initial_quantity set to available_quantity if not specified."""
        if 'available_quantity' not in validated_data:
            validated_data['available_quantity'] = validated_data.get('initial_quantity', 0)
        return super().create(validated_data)


class BatchListSerializer(serializers.ModelSerializer):
    """
    Lightweight serializer for batch lists with minimal fields.
    """
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    days_until_expiry = serializers.IntegerField(read_only=True)

    class Meta:
        model = Batch
        fields = [
            "batch_id",
            "batch_name",
            "product",
            "product_name",
            "supplier_name",
            "expiry_date",
            "available_quantity",
            "selling_price",
            "days_until_expiry",
            "is_active",
        ]










# New serializer for line items
class ProductPurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    batch_name = serializers.CharField(required=False, allow_blank=True)
    batch_info = serializers.SerializerMethodField()

    class Meta:
        model = ProductPurchaseItem
        fields = [
            "item_id",
            "product",
            "product_name",
            "batch",
            "batch_name",
            "batch_info",
            "purchase_price",
            "selling_price",
            "mrp",
            "quantity",
            "gst",
        ]
        extra_kwargs = {
            "item_id": {"read_only": True},
            "batch": {"required": False, "allow_null": True},
            "mrp": {"required": False, "allow_null": True},
        }

    def get_batch_info(self, obj):
        if obj.batch:
            return {
                "batch_id": obj.batch.batch_id,
                "batch_name": obj.batch.batch_name,
                "expiry_date": obj.batch.expiry_date,
                "available_quantity": obj.batch.available_quantity,
            }
        return None

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value
    def validate_purchase_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Purchase price must be greater than 0.")
        return value
    def validate_selling_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Selling price must be greater than 0.")
        return value

class ProductPurchaseSerializer(serializers.ModelSerializer):
    invoice_file_url = serializers.SerializerMethodField()
    supplier_name = serializers.CharField(source='supplier.supplier_name', read_only=True)
    items = ProductPurchaseItemSerializer(many=True)

    class Meta:
        model = ProductPurchase
        fields = [
            "product_purchase_id",
            "supplier",
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "invoice_file",
            "invoice_file_url",
            "created_at",
            "items",
        ]
        extra_kwargs = {
            "product_purchase_id": {"read_only": True},
            "created_at": {"read_only": True},
            "invoice_file": {"required": False, "allow_blank": True},
            "invoice_file_url": {"read_only": True},
        }

    def get_invoice_file_url(self, obj):
        """
        Build full URL for invoice file.
        The invoice_file is stored as media/invoices/filename in the database (without leading /).
        We prepend the host URL and / to make it a full accessible URL.
        """
        if obj.invoice_file:
            request = self.context.get('request')
            # invoice_file is stored as media/invoices/filename (without leading /)
            # Add leading / for URL construction
            invoice_path = obj.invoice_file if obj.invoice_file.startswith('/') else f"/{obj.invoice_file}"
            if request:
                scheme = request.scheme
                host = request.get_host()
                return f"{scheme}://{host}{invoice_path}"
            return invoice_path
        return None

    def create(self, validated_data):
        items_data = validated_data.pop('items')
        purchase = ProductPurchase.objects.create(**validated_data)
        for item_data in items_data:
            ProductPurchaseItem.objects.create(product_purchase=purchase, **item_data)
        return purchase


class SupplierPaymentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    batch_name = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payment_proof_url = serializers.SerializerMethodField()

    class Meta:
        model = SupplierPayment
        fields = [
            "supplier_payment_id",
            "invoice_number",
            "product_purchase",
            "supplier_name",
            "product_name",
            "batch_name",
            "amount",
            "payment_mode",
            "payment_date",
            "payment_status",
            "payment_proof",
            "payment_proof_url",
            "note",
        ]
        extra_kwargs = {
            "supplier_payment_id": {"read_only": True},
            "payment_status": {"read_only": True},
            "payment_proof": {"required": False, "allow_blank": True, "allow_null": True},
            "payment_proof_url": {"read_only": True},
            "note": {"required": False, "allow_blank": True, "allow_null": True},
        }

    def get_supplier_name(self, obj):
        return obj.product_purchase.supplier.supplier_name if obj.product_purchase and obj.product_purchase.supplier else None

    def get_product_name(self, obj):
        # If there are multiple items, this will just show the first product name (customize as needed)
        if obj.product_purchase and hasattr(obj.product_purchase, 'items'):
            items = obj.product_purchase.items.all()
            if items:
                return items[0].product.product_name
        return None

    def get_batch_name(self, obj):
        if obj.product_purchase and hasattr(obj.product_purchase, 'items'):
            items = obj.product_purchase.items.all()
            if items:
                return items[0].batch_name
        return None

    def get_payment_status(self, obj):
        return "received"

    def get_payment_proof_url(self, obj):
        """
        Build full URL for payment proof file.
        The payment_proof is stored as media/proof/filename in the database (same pattern as invoice_file: media/invoices/filename).
        We prepend the host URL and / to make it a full accessible URL.
        """
        if obj.payment_proof:
            request = self.context.get('request')
            # payment_proof is stored as media/proof/filename (without leading /)
            # Add leading / for URL construction
            proof_path = obj.payment_proof if obj.payment_proof.startswith('/') else f"/{obj.payment_proof}"
            if request:
                scheme = request.scheme
                host = request.get_host()
                return f"{scheme}://{host}{proof_path}"
            return proof_path
        return None

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than 0.")
        return value

    def validate(self, data):
        """
        Validate that the payment amount does not exceed the outstanding invoice amount.
        """
        product_purchase = data.get('product_purchase')
        amount = data.get('amount')
        
        if product_purchase and amount:
            # Handle case where product_purchase might be an ID (integer) or an object
            if isinstance(product_purchase, (int, str)):
                try:
                    product_purchase = ProductPurchase.objects.get(product_purchase_id=int(product_purchase))
                except ProductPurchase.DoesNotExist:
                    raise serializers.ValidationError({
                        'product_purchase': 'Invalid product purchase ID.'
                    })
            
            # Calculate total invoice amount from purchase items
            total_amount = 0
            if hasattr(product_purchase, 'items'):
                items_qs = product_purchase.items.all()
                for item in items_qs:
                    purchase_price = float(item.purchase_price or 0)
                    quantity = float(item.quantity or 0)
                    gst = float(item.gst or 0)
                    line_total = purchase_price * quantity * (1 + gst / 100)
                    total_amount += line_total
            
            # Calculate total already paid (excluding current payment if updating)
            payment_agg = SupplierPayment.objects.filter(
                product_purchase_id=product_purchase.product_purchase_id
            )
            
            # If updating an existing payment, exclude it from the total paid calculation
            if self.instance:
                payment_agg = payment_agg.exclude(supplier_payment_id=self.instance.supplier_payment_id)
            
            total_paid = float(payment_agg.aggregate(total_paid=Sum("amount"))["total_paid"] or 0)
            
            # Calculate outstanding amount
            outstanding_amount = max(total_amount - total_paid, 0)
            
            # Validate that payment amount doesn't exceed outstanding amount
            if float(amount) > outstanding_amount:
                raise serializers.ValidationError({
                    'amount': f'Payment amount (₹{amount:.2f}) cannot exceed the outstanding invoice amount (₹{outstanding_amount:.2f}). '
                              f'Invoice total: ₹{total_amount:.2f}, Already paid: ₹{total_paid:.2f}, Outstanding: ₹{outstanding_amount:.2f}'
                })
        
        return data

    def create(self, validated_data):
        """
        Create a new SupplierPayment instance.
        Explicitly ensure payment_proof is saved.
        """
        import logging
        logger = logging.getLogger(__name__)
        
        # Log validated_data to debug
        logger.info(f"SupplierPaymentSerializer.create() - validated_data keys: {validated_data.keys()}")
        logger.info(f"SupplierPaymentSerializer.create() - payment_proof value: {validated_data.get('payment_proof')}")
        
        # Create the payment instance with all validated data (including payment_proof)
        payment = SupplierPayment.objects.create(**validated_data)
        
        # Log after creation to verify payment_proof was saved
        logger.info(f"SupplierPayment created - ID: {payment.supplier_payment_id}, payment_proof: {payment.payment_proof}")
        
        return payment


# ============================================================================
# CUSTOMER FLOW SERIALIZERS
# ============================================================================

class CustomerSerializer(serializers.ModelSerializer):
    """Serializer for customer management."""
    class Meta:
        model = Customer
        fields = [
            "customer_id",
            "full_name",
            "email",
            "mobile_number",
            "whatsapp_number",
            "address",
            "gst_number",
            "created_via_bot",
            "source_bot",
            "bot_payload",
            "seller_user",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "customer_id": {"read_only": True},
            "seller_user": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "created_via_bot": {"read_only": True},
            "source_bot": {"read_only": True},
            "bot_payload": {"read_only": True},
            "whatsapp_number": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
            "gst_number": {"required": False, "allow_blank": True},
        }


class ProductListSerializer(serializers.ModelSerializer):
    """Serializer for displaying product list with available stock and batch info."""
    available_stock = serializers.SerializerMethodField()
    batches_available = serializers.SerializerMethodField()
    near_expiry_batch = serializers.SerializerMethodField()
    batch_wise_quantities = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "product_id",
            "product_name",
            "category",
            "brand",
            "unit",
            "sale_price",
            "mrp",
            "gst",
            "available_stock",
            "batches_available",
            "near_expiry_batch",
            "batch_wise_quantities",
        ]

    def get_available_stock(self, obj):
        """Calculate available stock using the same method as InventorySummaryAPIView.
        Uses inventory transaction calculation: stock_in - stock_out - sold_to_customer
        This ensures consistency with the ProductList page display.
        """
        from django.db.models import Sum
        
        # Get stock in from inventory transactions
        stock_in = InventoryTransaction.objects.filter(
            product=obj,
            transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN
        ).aggregate(total=Sum('quantity'))['total'] or 0

        # Get stock out from inventory transactions
        stock_out = InventoryTransaction.objects.filter(
            product=obj,
            transaction_type=InventoryTransaction.TRANSACTION_TYPE_OUT
        ).aggregate(total=Sum('quantity'))['total'] or 0

        # Get quantity sold to customers from customer purchases
        sold_to_customer = CustomerPurchaseItem.objects.filter(
            product=obj
        ).aggregate(total=Sum('quantity'))['total'] or 0

        # Available stock = stock_in - stock_out - sold_to_customer
        available_stock = stock_in - stock_out - sold_to_customer
        return max(available_stock, 0)

    def get_batches_available(self, obj):
        """Get count of active batches with stock."""
        return Batch.objects.filter(
            product=obj,
            is_active=True,
            available_quantity__gt=0
        ).count()

    def get_near_expiry_batch(self, obj):
        """Get the nearest expiry batch for this product."""
        from django.utils import timezone
        from django.db.models import F, Q
        
        today = timezone.now().date()
        batch = Batch.objects.filter(
            product=obj,
            is_active=True,
            available_quantity__gt=0
        ).filter(
            Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
        ).order_by(
            F('expiry_date').asc(nulls_last=True)
        ).first()
        
        if batch:
            return {
                "batch_id": batch.batch_id,
                "batch_name": batch.batch_name,
                "expiry_date": batch.expiry_date,
                "available_quantity": batch.available_quantity,
                "selling_price": batch.selling_price,
                "days_until_expiry": batch.days_until_expiry,
            }
        return None

    def get_batch_wise_quantities(self, obj):
        """Get detailed list of all batches with their quantities for this product."""
        batches = Batch.objects.filter(
            product=obj,
            is_active=True,
            available_quantity__gt=0
        ).order_by('expiry_date')
        
        batch_list = []
        for batch in batches:
            batch_list.append({
                "batch_id": batch.batch_id,
                "batch_name": batch.batch_name,
                "supplier_id": batch.supplier_id,
                "supplier_name": batch.supplier.supplier_name if batch.supplier else None,
                "expiry_date": batch.expiry_date,
                "available_quantity": batch.available_quantity,
                "purchase_price": float(batch.purchase_price) if batch.purchase_price else None,
                "selling_price": float(batch.selling_price) if batch.selling_price else None,
                "days_until_expiry": batch.days_until_expiry,
            })
        return batch_list


class CustomerCartSerializer(serializers.ModelSerializer):
    """Serializer for customer cart items with batch support."""
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    sale_price = serializers.DecimalField(source='product.sale_price', read_only=True, max_digits=12, decimal_places=2)
    mrp = serializers.DecimalField(source='product.mrp', read_only=True, max_digits=12, decimal_places=2)
    gst = serializers.DecimalField(source='product.gst', read_only=True, max_digits=5, decimal_places=2)
    available_stock = serializers.SerializerMethodField()
    batch_info = serializers.SerializerMethodField()

    class Meta:
        model = CustomerCart
        fields = [
            "cart_id",
            "customer",
            "product",
            "product_name",
            "batch",
            "batch_info",
            "quantity",
            "sale_price",
            "mrp",
            "gst",
            "available_stock",
            "added_at",
            "updated_at",
        ]
        extra_kwargs = {
            "cart_id": {"read_only": True},
            "product_name": {"read_only": True},
            "sale_price": {"read_only": True},
            "mrp": {"read_only": True},
            "gst": {"read_only": True},
            "available_stock": {"read_only": True},
            "batch_info": {"read_only": True},
            "added_at": {"read_only": True},
            "updated_at": {"read_only": True},
            "batch": {"required": False, "allow_null": True},
        }

    def get_batch_info(self, obj):
        """Get batch information if available."""
        if obj.batch:
            return {
                "batch_id": obj.batch.batch_id,
                "batch_name": obj.batch.batch_name,
                "expiry_date": obj.batch.expiry_date,
                "available_quantity": obj.batch.available_quantity,
                "selling_price": obj.batch.selling_price,
                "mrp": obj.batch.mrp,
            }
        return None

    def get_available_stock(self, obj):
        """Calculate available stock from batch or inventory transactions."""
        from django.db.models import Sum
        
        # If batch is specified, return batch available quantity
        if obj.batch:
            return obj.batch.available_quantity
        
        # Otherwise calculate from inventory transactions
        stock_in = InventoryTransaction.objects.filter(
            product=obj.product,
            transaction_type=InventoryTransaction.TRANSACTION_TYPE_IN
        ).aggregate(total=Sum('quantity'))['total'] or 0

        stock_out = InventoryTransaction.objects.filter(
            product=obj.product,
            transaction_type=InventoryTransaction.TRANSACTION_TYPE_OUT
        ).aggregate(total=Sum('quantity'))['total'] or 0

        return stock_in - stock_out

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value


class CustomerPurchaseItemSerializer(serializers.ModelSerializer):
    """Serializer for customer purchase line items with batch support."""
    product_name = serializers.CharField(source='product.product_name', read_only=True)
    batch_info = serializers.SerializerMethodField()

    class Meta:
        model = CustomerPurchaseItem
        fields = [
            "item_id",
            "customer_purchase",
            "product",
            "product_name",
            "batch",
            "batch_info",
            "quantity",
            "unit_price",
            "gst",
            "line_total",
        ]
        extra_kwargs = {
            "item_id": {"read_only": True},
            "product_name": {"read_only": True},
            "line_total": {"read_only": True},
            "batch_info": {"read_only": True},
            "batch": {"required": False, "allow_null": True},
        }

    def get_batch_info(self, obj):
        """Get batch information if available."""
        if obj.batch:
            return {
                "batch_id": obj.batch.batch_id,
                "batch_name": obj.batch.batch_name,
                "expiry_date": obj.batch.expiry_date,
            }
        return None

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0.")
        return value

    def validate_unit_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Unit price cannot be negative.")
        return value


class CustomerPurchaseSerializer(serializers.ModelSerializer):
    """Serializer for customer purchase/order."""
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)
    items = CustomerPurchaseItemSerializer(many=True, read_only=True)
    invoice_file_url = serializers.SerializerMethodField()

    class Meta:
        model = CustomerPurchase
        fields = [
            "purchase_id",
            "customer",
            "customer_name",
            "invoice_number",
            "invoice_date",
            "invoice_file",
            "invoice_file_url",
            "total_amount",
            "items",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "purchase_id": {"read_only": True},
            "invoice_number": {"read_only": True},
            "invoice_date": {"read_only": True},
            "invoice_file": {"read_only": True},
            "invoice_file_url": {"read_only": True},
            "customer_name": {"read_only": True},
            "items": {"read_only": True},
            "total_amount": {"read_only": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
        }

    def get_invoice_file_url(self, obj):
        if obj.invoice_file:
            return f"/media/{obj.invoice_file}"
        return None


class CustomerPaymentSerializer(serializers.ModelSerializer):
    """Serializer for customer payments."""
    customer_name = serializers.SerializerMethodField()
    invoice_total = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payment_proof_url = serializers.SerializerMethodField()

    class Meta:
        model = CustomerPayment
        fields = [
            "payment_id",
            "invoice_number",
            "customer_purchase",
            "customer_name",
            "invoice_total",
            "amount",
            "payment_mode",
            "payment_date",
            "payment_status",
            "payment_proof",
            "payment_proof_url",
            "note",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "payment_id": {"read_only": True},
            "invoice_number": {"required": False},  # Will be auto-populated from customer_purchase
            "customer_name": {"read_only": True},
            "invoice_total": {"read_only": True},
            "payment_status": {"read_only": True},
            "payment_proof": {"required": False, "allow_blank": True, "allow_null": True},
            "payment_proof_url": {"read_only": True},
            "note": {"required": False, "allow_blank": True, "allow_null": True},
            "created_at": {"read_only": True},
            "updated_at": {"read_only": True},
        }

    def get_customer_name(self, obj):
        return obj.customer_purchase.customer.full_name if obj.customer_purchase and obj.customer_purchase.customer else None

    def get_invoice_total(self, obj):
        return obj.customer_purchase.total_amount if obj.customer_purchase else None

    def get_payment_status(self, obj):
        return "received"

    def get_payment_proof_url(self, obj):
        """
        Build full URL for payment proof file.
        The payment_proof is stored as media/proof/filename in the database (same pattern as supplier payment).
        We prepend the host URL and / to make it a full accessible URL.
        """
        if obj.payment_proof:
            request = self.context.get('request')
            # payment_proof is stored as media/proof/filename (without leading /)
            # Add leading / for URL construction
            proof_path = obj.payment_proof if obj.payment_proof.startswith('/') else f"/{obj.payment_proof}"
            if request:
                scheme = request.scheme
                host = request.get_host()
                return f"{scheme}://{host}{proof_path}"
            return proof_path
        return None

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than 0.")
        return value

    def validate(self, data):
        """
        Validate that the payment amount does not exceed the outstanding invoice amount.
        Also automatically fetch invoice_number from customer_purchase.
        """
        customer_purchase = data.get('customer_purchase')
        amount = data.get('amount')
        
        # Automatically fetch invoice_number from customer_purchase
        if customer_purchase:
            # Handle case where customer_purchase might be an ID (integer) or an object
            if isinstance(customer_purchase, (int, str)):
                try:
                    customer_purchase = CustomerPurchase.objects.get(purchase_id=int(customer_purchase))
                except CustomerPurchase.DoesNotExist:
                    raise serializers.ValidationError({
                        'customer_purchase': 'Invalid customer purchase ID.'
                    })
            
            # Set invoice_number from customer_purchase
            data['invoice_number'] = customer_purchase.invoice_number
        elif not data.get('invoice_number'):
            raise serializers.ValidationError({
                'customer_purchase': 'customer_purchase is required to automatically fetch invoice_number.'
            })
        
        # Validate payment amount doesn't exceed outstanding amount
        if customer_purchase and amount:
            # Get total amount from customer purchase
            total_amount = float(customer_purchase.total_amount or 0)
            
            # Calculate total already paid (excluding current payment if updating)
            payment_agg = CustomerPayment.objects.filter(
                customer_purchase_id=customer_purchase.purchase_id
            )
            
            # If updating an existing payment, exclude it from the total paid calculation
            if self.instance:
                payment_agg = payment_agg.exclude(payment_id=self.instance.payment_id)
            
            total_paid = float(payment_agg.aggregate(total_paid=Sum("amount"))["total_paid"] or 0)
            
            # Calculate outstanding amount
            outstanding_amount = max(total_amount - total_paid, 0)
            
            # Validate that payment amount doesn't exceed outstanding amount
            if float(amount) > outstanding_amount:
                raise serializers.ValidationError({
                    'amount': f'Payment amount (₹{amount:.2f}) cannot exceed the outstanding invoice amount (₹{outstanding_amount:.2f}). '
                              f'Invoice total: ₹{total_amount:.2f}, Already paid: ₹{total_paid:.2f}, Outstanding: ₹{outstanding_amount:.2f}'
                })
        
        return data

    def create(self, validated_data):
        """Ensure invoice_number is set from customer_purchase."""
        customer_purchase = validated_data.get('customer_purchase')
        if customer_purchase and not validated_data.get('invoice_number'):
            validated_data['invoice_number'] = customer_purchase.invoice_number
        return super().create(validated_data)


class CategorySerializer(serializers.ModelSerializer):
    """
    Serializer for Category model.
    """
    category_id = serializers.IntegerField(read_only=True)
    seller_user = serializers.PrimaryKeyRelatedField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Category
        fields = [
            "category_id",
            "category_name",
            "seller_user",
            "description",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "category_name": {"required": True},
            "description": {"required": False, "allow_blank": True},
        }

    def validate_category_name(self, value):
        """Validate that category name is not empty."""
        if not value or not value.strip():
            raise serializers.ValidationError("Category name cannot be empty.")
        return value.strip()

    def create(self, validated_data):
        """Create a category and set seller_user from request context."""
        # Get seller_user from context (set by the view)
        seller_user = self.context.get('seller_user')
        if seller_user:
            validated_data['seller_user'] = seller_user
        return super().create(validated_data)